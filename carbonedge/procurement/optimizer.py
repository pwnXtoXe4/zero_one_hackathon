"""
CVaR Procurement Optimizer

Based on Abate et al. (2021) two-stage stochastic programming approach
for allowance procurement under the EU ETS.

Given Sybilion's adjusted forecast bands (mean + CI at each horizon),
the optimizer finds the optimal purchase schedule that minimizes:
  (1 - lambda) * expected_cost + lambda * CVaR(cost)

where CVaR = conditional value at risk (average cost in worst alpha% of paths).

For procurement: lambda controls risk aversion.
  lambda = 0.0  -> risk-neutral (buy when cheapest on average)
  lambda = 0.3  -> balanced (hedge against worst outcomes)
  lambda = 0.5  -> conservative (prioritize avoiding very expensive outcomes)
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

try:
    from scipy.optimize import minimize
    _HAVE_SCIPY = True
except ImportError:  # pragma: no cover - exercised only when scipy missing
    _HAVE_SCIPY = False

logger = logging.getLogger(__name__)

DEFAULT_MONTE_CARLO_PATHS = 10_000
DEFAULT_RISK_LAMBDA = 0.3       # moderate risk aversion
DEFAULT_CVAR_ALPHA = 0.95       # 5% worst outcomes


@dataclass
class AllocationConstraints:
    """Hard allocation bounds derived from the enhancement layer signals.

    Each field is a fraction in [0, 1]; values outside the natural extremes
    (e.g. min_spot_fraction=0.0, max_spot_fraction=1.0) are treated as inactive.
    `binding_reasons` captures *why* a constraint was added so the agent can
    explain its plan.

    The optimizer enforces these as SLSQP constraints AND filters infeasible
    vertex candidates. If two constraints conflict (e.g. min_spot > max_spot)
    the optimizer silently drops the conflict pair and logs it.
    """
    min_spot_fraction: float = 0.0
    max_spot_fraction: float = 1.0
    min_front_fraction: float = 0.0      # min mass at horizons <= 3 (excludes spot)
    max_back_fraction: float = 1.0       # max mass at horizons >= 6
    max_single_fraction: float = 1.0     # cap any single bucket -- forces spread
    binding_reasons: List[str] = field(default_factory=list)

    def resolve_conflicts(self) -> List[str]:
        """Detect infeasible combinations and relax them. Returns dropped reasons."""
        dropped: List[str] = []
        if self.min_spot_fraction > self.max_spot_fraction:
            dropped.append(
                f"spot min({self.min_spot_fraction:.2f}) > max({self.max_spot_fraction:.2f}) -- both dropped"
            )
            self.min_spot_fraction = 0.0
            self.max_spot_fraction = 1.0
        # front-load + back-load floor/ceiling conflict
        if self.min_front_fraction + self.min_spot_fraction > 1.0:
            dropped.append("min_spot + min_front > 1.0 -- min_front dropped")
            self.min_front_fraction = max(0.0, 1.0 - self.min_spot_fraction)
        return dropped


@dataclass
class PurchaseWindow:
    """A single purchase event in the procurement plan."""
    horizon: int            # months from now (1-12)
    label: str              # human-readable label
    tons: int               # quantity to purchase
    expected_price: float   # EUR/ton, midpoint of adjusted band
    price_low: float        # low end of adjusted band (mu - 2 sigma)
    price_high: float       # high end of adjusted band (mu + 2 sigma)
    cost_expected: float    # expected total cost in EUR
    cost_worst_case: float  # per-window cost at the +2 sigma UPPER BAND (a per-line
                            # uncertainty band, NOT a CVaR tail). The plan-level
                            # ProcurementPlan.total_cost_worst_case carries the CVaR.


@dataclass
class ProcurementPlan:
    """Full procurement plan for a compliance period."""
    total_tons: int
    windows: List[PurchaseWindow]
    total_cost_expected: float
    total_cost_worst_case: float  # CVaR (avg cost in worst alpha% of MC paths) of the
                                  # chosen allocation -- consistent with the CVaR objective
                                  # the optimizer minimises. NOT the single max path.
    cost_if_all_now: float
    expected_savings: float
    worst_case_savings: float     # cost_if_all_now - total_cost_worst_case (CVaR-based)
    strategy: str           # "FRONT_LOAD", "BALANCED", "BACK_LOAD", "LUMP_SUM"
    reasoning: str
    # Compliance accounting fields (#1). For normal plans total_tons == the full
    # obligation and these default to 0/unset. For a partial-buy plan (e.g.
    # FREEZE buys only 25%), `total_tons` is the tons ACTUALLY PURCHASED, while:
    #   tons_required        : the full mandatory obligation
    #   uncovered_tons       : obligation NOT yet purchased (deferred, NOT saved)
    #   deferred_liability_eur : approx EUR still owed to cover uncovered_tons
    #                            (uncovered_tons * current_price) -- a liability,
    #                            never booked as savings.
    tons_required: int = 0
    uncovered_tons: int = 0
    deferred_liability_eur: float = 0.0
    # Diagnostics populated by the optimizer AND by callers
    # (decision_agent.make_procurement_decision) for audit / trace logging.
    # Optimizer keys: 'solver' (status string), 'max_path_cost' (np.max of MC
    # path costs -- the single worst path, kept for reference), 'seed',
    # 'mc_floor_fraction'. Caller keys: 'driver_shift', 'structural_shift',
    # 'demand_shift', 'total_mean_shift', 'trend_log_return',
    # 'trend_guard_active', 'min_spot', 'max_spot', 'max_back', 'max_single',
    # 'constraint_reasons', 'risk_lambda', 'optimizer_expected_cost_shifted',
    # 'optimizer_worst_case_shifted'.
    diagnostics: Dict[str, object] = field(default_factory=dict)


def _sample_price_path(
    horizons: List[int],
    mu: Dict[int, float],
    sigma: Dict[int, float],
    correlation: float = 0.7,
    rng: Optional[np.random.Generator] = None,
    floor_counter: Optional[Dict[str, int]] = None,
) -> Dict[int, float]:
    """Generate one correlated price path across horizons.

    `floor_counter` (optional) is a shared mutable dict; when provided we
    increment 'floored'/'total' so the caller can detect if the 1.0 price
    floor is engaging on a meaningful fraction of paths (a sign that mu/sigma
    are mis-scaled and the MC is sampling negative prices).
    """
    if rng is None:
        rng = np.random.default_rng()
    n = len(horizons)
    # ---- Validate mu/sigma finite at entry (#16) ----
    # A NaN/inf mean or sigma would silently propagate through the cholesky
    # and the objective, producing a meaningless "optimum". Fail loudly.
    for h in horizons:
        if not np.isfinite(mu[h]):
            raise ValueError(f"_sample_price_path: non-finite mu at horizon {h}: {mu[h]!r}")
        if not np.isfinite(sigma[h]):
            raise ValueError(f"_sample_price_path: non-finite sigma at horizon {h}: {sigma[h]!r}")

    cov = np.zeros((n, n))
    for i, hi in enumerate(horizons):
        for j, hj in enumerate(horizons):
            cov[i, j] = correlation ** abs(i - j) * sigma[hi] * sigma[hj]

    # ---- Cholesky with covariance-scaled jitter + LinAlgError fallback (#16) ----
    # The fixed 1e-6 jitter is meaningless when prices/sigmas are O(100); scale
    # the jitter to the covariance magnitude so the regularisation is consistent
    # across price scales. If the matrix is still not PD, fall back to a
    # diagonal (uncorrelated) covariance and log it rather than crashing.
    diag_scale = float(np.mean(np.diag(cov))) if n else 1.0
    jitter = max(diag_scale * 1e-9, 1e-12)
    try:
        L = np.linalg.cholesky(cov + np.eye(n) * jitter)
    except np.linalg.LinAlgError:
        logger.warning(
            "_sample_price_path: cholesky failed (cov not PD); falling back to "
            "diagonal covariance (uncorrelated horizons)."
        )
        L = np.diag(np.sqrt(np.maximum(np.diag(cov), 0.0)))
    z = rng.standard_normal(n)
    shocks = L @ z

    path = {}
    for idx, h in enumerate(horizons):
        raw = mu[h] + shocks[idx]
        if floor_counter is not None:
            floor_counter["total"] = floor_counter.get("total", 0) + 1
            if raw < 1.0:
                floor_counter["floored"] = floor_counter.get("floored", 0) + 1
        path[h] = max(1.0, raw)
    return path


def optimize_procurement(
    forecast_mean: Dict[int, float],
    forecast_sigma: Dict[int, float],
    total_tons: int,
    purchase_windows: List[int],
    current_price: float,
    confidence_multiplier: float = 1.0,
    volatility_multiplier: float = 1.0,
    front_load_bias: float = 0.0,
    risk_lambda: float = DEFAULT_RISK_LAMBDA,
    cvar_alpha: float = DEFAULT_CVAR_ALPHA,
    n_paths: int = DEFAULT_MONTE_CARLO_PATHS,
    constraints: Optional[AllocationConstraints] = None,
    seed: Optional[int] = None,
) -> ProcurementPlan:
    """
    CVaR optimization of procurement schedule.

    Parameters
    ----------
    forecast_mean : {horizon: mean price}
    forecast_sigma : {horizon: std dev of price (adjusted by enhancement layer)}
    total_tons : total allowances needed
    purchase_windows : list of horizon months to buy at
    current_price : latest EUA price
    confidence_multiplier : from regime enhancer (widens sigma)
    volatility_multiplier : from EPU modulator (widens sigma)
    front_load_bias : from driver filter (-0.3 to +0.3)
    risk_lambda : risk aversion weight (0 = risk neutral, 1 = max risk averse)
    cvar_alpha : CVaR confidence level
    n_paths : monte-carlo simulation paths
    seed : RNG seed for the Monte-Carlo draw. When None, a deterministic-but-
        input-varying seed is derived from a hash of the key inputs so that
        DIFFERENT scenarios draw DIFFERENT noise (the old fixed seed=42 made
        every scenario share identical MC paths) while remaining reproducible
        for identical inputs.
    """
    horizons = sorted(forecast_mean.keys())
    if not purchase_windows:
        purchase_windows = [h for h in horizons if h <= 6]
    logger.debug(
        "optimize_procurement enter: %d horizons, windows=%s, tons=%d, "
        "conf=%.2fx, vol=%.2fx, front_load=%+.3f, lambda=%.2f, alpha=%.2f, paths=%d",
        len(horizons), purchase_windows, total_tons,
        confidence_multiplier, volatility_multiplier, front_load_bias,
        risk_lambda, cvar_alpha, n_paths,
    )

    # Apply enhancement multipliers to sigma.
    # When forecast_sigma is missing for a horizon, use the median sigma across
    # available horizons. If no sigma data at all, use historical EUA volatility
    # (conservative: 30% annualized vol, monthly = 30/sqrt(12) ≈ 8.7% -> CV 0.25).
    median_sigma = None
    sigmas_available = [s for s in forecast_sigma.values() if s > 0]
    if sigmas_available:
        median_sigma = float(np.median(sigmas_available))
    else:
        median_sigma = forecast_mean.get(1, current_price) * 0.25
        logger.debug(
            "optimize_procurement: no sigmas in forecast, using 25%% of mu1 fallback (%.2f)",
            median_sigma,
        )

    adjusted_sigma = {}
    for h in purchase_windows:
        base_sigma = forecast_sigma.get(h, median_sigma)
        adjusted_sigma[h] = base_sigma * confidence_multiplier * volatility_multiplier
    adjusted_mu = {h: forecast_mean[h] for h in purchase_windows}

    # ---- Generate correlated MC price paths for the purchase horizons ----
    # Derive a deterministic-but-input-varying seed when none is supplied, so
    # different scenarios (different forecast means / tons / risk_lambda) draw
    # DIFFERENT noise instead of all sharing the old hard-coded seed=42. Same
    # inputs -> same seed -> reproducible.
    if seed is None:
        seed_material = (
            tuple(sorted(forecast_mean.items())),
            int(total_tons),
            round(float(risk_lambda), 6),
        )
        # Mask to 32 bits for a stable, portable numpy seed.
        seed = abs(hash(seed_material)) % (2 ** 32)
    logger.debug("optimize_procurement: MC seed=%d (n_paths=%d)", seed, n_paths)
    rng = np.random.default_rng(seed)
    mc_floor_counter: Dict[str, int] = {"floored": 0, "total": 0}
    horizon_prices = np.zeros((n_paths, len(purchase_windows)))
    for p in range(n_paths):
        path = _sample_price_path(
            purchase_windows, adjusted_mu, adjusted_sigma,
            rng=rng, floor_counter=mc_floor_counter,
        )
        for j, h in enumerate(purchase_windows):
            horizon_prices[p, j] = path[h]

    # If the 1.0 price floor engaged on a meaningful fraction of samples, the
    # mu/sigma are likely mis-scaled (MC sampling negative prices) -> warn (#16).
    floor_fraction = (
        mc_floor_counter["floored"] / mc_floor_counter["total"]
        if mc_floor_counter["total"] else 0.0
    )
    if floor_fraction > 0.01:
        logger.warning(
            "optimize_procurement: price floor (1.0) engaged on %.1f%% of MC samples "
            "-- mu/sigma may be mis-scaled (negative prices being clamped).",
            floor_fraction * 100,
        )

    # ---- Add spot-at-NOW as an additional choice with no uncertainty ----
    # This lets the optimizer naturally pick "buy all now" when the expected
    # forward cost exceeds the spot, rather than forcing it to spread.
    spot_column = np.full((n_paths, 1), float(current_price))
    all_prices = np.hstack([spot_column, horizon_prices])
    all_horizons = [0] + purchase_windows  # 0 == buy now
    n_choices = len(all_horizons)

    # ---- CVaR objective ----
    cvar_cutoff = int(n_paths * cvar_alpha)
    def objective(fractions: np.ndarray) -> float:
        costs = all_prices @ fractions * total_tons
        e_cost = float(np.mean(costs))
        sorted_c = np.sort(costs)
        cvar = float(np.mean(sorted_c[cvar_cutoff:]))
        return (1.0 - risk_lambda) * e_cost + risk_lambda * cvar

    # ---- Initial guess + soft bias toward front_load preference ----
    # The bias comes from the enhancement layer; it's a prior, not a hard rule.
    # An exponential weighting on horizon distance, signed by the bias, gives
    # the optimizer a sensible starting point in a high-dim search space.
    horizon_array = np.array(all_horizons, dtype=float)
    if abs(front_load_bias) > 1e-6:
        weights = np.exp(-front_load_bias * horizon_array / max(horizon_array.max(), 1.0))
        x0 = weights / weights.sum()
    else:
        x0 = np.ones(n_choices) / n_choices

    # ---- Resolve layer-driven allocation constraints ----
    alloc_cons = constraints if constraints is not None else AllocationConstraints()
    dropped = alloc_cons.resolve_conflicts()
    for d in dropped:
        logger.warning("Constraint conflict: %s", d)

    # Map fractions to spot/front/back masks for constraint evaluation.
    # Front bucket: horizons in [1, 3] (exclusive of spot, inclusive of h<=3).
    # Back bucket: horizons >= 6.
    spot_idx = 0
    front_idx = [i for i, h in enumerate(all_horizons) if 0 < h <= 3]
    back_idx = [i for i, h in enumerate(all_horizons) if h >= 6]

    def _feasible(frac: np.ndarray) -> bool:
        if frac[spot_idx] < alloc_cons.min_spot_fraction - 1e-6:
            return False
        if frac[spot_idx] > alloc_cons.max_spot_fraction + 1e-6:
            return False
        if front_idx and float(np.sum(frac[front_idx])) < alloc_cons.min_front_fraction - 1e-6:
            return False
        if back_idx and float(np.sum(frac[back_idx])) > alloc_cons.max_back_fraction + 1e-6:
            return False
        if float(np.max(frac)) > alloc_cons.max_single_fraction + 1e-6:
            return False
        return True

    def _project(frac: np.ndarray) -> np.ndarray:
        """Best-effort projection to the feasible set (heuristic, not exact)."""
        f = np.clip(np.asarray(frac, dtype=float), 0.0, 1.0)
        # Cap single
        if alloc_cons.max_single_fraction < 1.0:
            f = np.minimum(f, alloc_cons.max_single_fraction)
        # Cap spot
        if f[spot_idx] > alloc_cons.max_spot_fraction:
            excess = f[spot_idx] - alloc_cons.max_spot_fraction
            f[spot_idx] = alloc_cons.max_spot_fraction
            # redistribute excess uniformly across non-spot
            non_spot = [i for i in range(n_choices) if i != spot_idx]
            if non_spot:
                f[non_spot] += excess / len(non_spot)
        # Cap back
        if back_idx and float(np.sum(f[back_idx])) > alloc_cons.max_back_fraction:
            mass = float(np.sum(f[back_idx]))
            excess = mass - alloc_cons.max_back_fraction
            f[back_idx] *= (alloc_cons.max_back_fraction / max(mass, 1e-9))
            # redistribute excess to front bucket (or spot)
            target = front_idx or [spot_idx]
            for j in target:
                f[j] += excess / len(target)
        # Floor spot
        if f[spot_idx] < alloc_cons.min_spot_fraction:
            deficit = alloc_cons.min_spot_fraction - f[spot_idx]
            f[spot_idx] = alloc_cons.min_spot_fraction
            non_spot = [i for i in range(n_choices) if i != spot_idx]
            if non_spot:
                mass = float(np.sum(f[non_spot]))
                if mass > deficit:
                    f[non_spot] *= max(0.0, (mass - deficit) / mass)
                else:
                    f[non_spot] = 0.0
        # Floor front mass
        if front_idx and float(np.sum(f[front_idx])) < alloc_cons.min_front_fraction:
            deficit = alloc_cons.min_front_fraction - float(np.sum(f[front_idx]))
            for j in front_idx:
                f[j] += deficit / len(front_idx)
        # Renormalise to sum to 1
        s = float(np.sum(f))
        return f / s if s > 0 else np.ones(n_choices) / n_choices

    # ---- Constrained optimization with multi-start ----
    # The CVaR objective is piecewise-linear (sorted-mean of MC paths) so
    # gradient-based methods get stuck. We evaluate a small set of structural
    # candidates (each lump-sum vertex, equal split, the front-loaded prior)
    # and use the best feasible one as the SLSQP starting point.
    candidates: List[np.ndarray] = []
    # All-vertex candidates: one-hot at each choice (LUMP_SUM at each horizon)
    for i in range(n_choices):
        v = np.zeros(n_choices)
        v[i] = 1.0
        candidates.append(v)
    # Equal-split
    candidates.append(np.ones(n_choices) / n_choices)
    # Front-loaded prior
    candidates.append(x0)
    # Constraint-saturated candidates: bind floors/ceilings.
    if alloc_cons.min_spot_fraction > 0.0:
        v = np.zeros(n_choices)
        v[spot_idx] = alloc_cons.min_spot_fraction
        rest = 1.0 - alloc_cons.min_spot_fraction
        other = [i for i in range(n_choices) if i != spot_idx]
        for j in other:
            v[j] = rest / len(other)
        candidates.append(v)
    if alloc_cons.max_spot_fraction < 1.0:
        v = np.zeros(n_choices)
        v[spot_idx] = alloc_cons.max_spot_fraction
        rest = 1.0 - alloc_cons.max_spot_fraction
        other = [i for i in range(n_choices) if i != spot_idx]
        for j in other:
            v[j] = rest / len(other)
        candidates.append(v)

    best_obj = float("inf")
    best_sol = _project(x0)
    for c in candidates:
        c_proj = _project(c) if not _feasible(c) else c
        if not _feasible(c_proj):
            continue
        val = objective(c_proj)
        if val < best_obj:
            best_obj = val
            best_sol = c_proj
    logger.debug(
        "Best feasible candidate objective=%.0f at fractions=%s",
        best_obj, ", ".join(f"{f:.2f}" for f in best_sol),
    )

    solver_status = "best-candidate"
    if _HAVE_SCIPY:
        scipy_cons = [{"type": "eq", "fun": lambda f: float(np.sum(f) - 1.0)}]
        # Spot lower bound
        if alloc_cons.min_spot_fraction > 0.0:
            min_s = alloc_cons.min_spot_fraction
            scipy_cons.append({"type": "ineq", "fun": lambda f, m=min_s: float(f[spot_idx] - m)})
        # Spot upper bound
        if alloc_cons.max_spot_fraction < 1.0:
            max_s = alloc_cons.max_spot_fraction
            scipy_cons.append({"type": "ineq", "fun": lambda f, m=max_s: float(m - f[spot_idx])})
        # Front floor
        if front_idx and alloc_cons.min_front_fraction > 0.0:
            min_f = alloc_cons.min_front_fraction
            idx = list(front_idx)
            scipy_cons.append({"type": "ineq", "fun": lambda f, m=min_f, ix=idx: float(np.sum(f[ix]) - m)})
        # Back ceiling
        if back_idx and alloc_cons.max_back_fraction < 1.0:
            max_b = alloc_cons.max_back_fraction
            idx = list(back_idx)
            scipy_cons.append({"type": "ineq", "fun": lambda f, m=max_b, ix=idx: float(m - np.sum(f[ix]))})
        # Single cap (per-bucket)
        if alloc_cons.max_single_fraction < 1.0:
            ms = alloc_cons.max_single_fraction
            for i in range(n_choices):
                scipy_cons.append({"type": "ineq", "fun": lambda f, m=ms, idx=i: float(m - f[idx])})
        bounds = [(0.0, 1.0)] * n_choices
        try:
            result = minimize(
                objective, best_sol, method="SLSQP",
                bounds=bounds, constraints=scipy_cons,
                options={"ftol": 1e-7, "maxiter": 300},
            )
            if result.success and abs(result.x.sum() - 1.0) < 0.05:
                refined = np.clip(result.x, 0.0, 1.0)
                refined = refined / refined.sum()
                if _feasible(refined) and objective(refined) < best_obj:
                    best_sol = refined
                    best_obj = objective(refined)
                    solver_status = "best-candidate + SLSQP refinement"
                else:
                    solver_status = "best-candidate (SLSQP did not improve)"
            else:
                solver_status = f"best-candidate (SLSQP fail: {result.message})"
        except (ValueError, RuntimeError) as exc:  # pragma: no cover
            solver_status = f"best-candidate (scipy raised {exc!r})"
    else:
        solver_status = "best-candidate (scipy unavailable)"
    solution = best_sol

    # ---- Apply the solution: spot choice + horizon fractions ----
    spot_fraction = float(solution[0])
    horizon_fractions = np.array(solution[1:], dtype=float)
    logger.debug(
        "CVaR optimizer (%s): spot=%.3f, horizons=[%s]",
        solver_status, spot_fraction,
        ", ".join(f"h{h}:{f:.3f}" for h, f in zip(purchase_windows, horizon_fractions)),
    )

    # Compute realized E[cost] and CVaR on the chosen solution
    realized_costs = all_prices @ solution * total_tons
    expected_cost = float(np.mean(realized_costs))
    sorted_costs = np.sort(realized_costs)
    cvar_cost = float(np.mean(sorted_costs[cvar_cutoff:]))
    logger.debug(
        "CVaR optimizer realized: E[cost]=%.0f, CVaR%.0f=%.0f, worst=%.0f",
        expected_cost, cvar_alpha * 100, cvar_cost,
        float(np.max(realized_costs)),
    )

    # Baseline: buy all now at spot
    cost_all_now = total_tons * current_price

    # ---- Build per-event windows including the spot choice when picked ----
    window_labels = {1: "NOW", 2: "M2", 3: "M3", 4: "M4", 6: "M6", 9: "M9", 12: "M12"}
    windows: List[PurchaseWindow] = []
    if spot_fraction > 0.005:
        qty = int(round(total_tons * spot_fraction))
        windows.append(PurchaseWindow(
            horizon=1,  # spot is "buy this month"
            label="SPOT",
            tons=qty,
            expected_price=float(current_price),
            price_low=float(current_price),
            price_high=float(current_price),
            cost_expected=qty * float(current_price),
            cost_worst_case=qty * float(current_price),
        ))
    for i, h in enumerate(purchase_windows):
        frac = float(horizon_fractions[i])
        if frac < 0.005:  # skip dust allocations
            continue
        qty = int(round(total_tons * frac))
        mu_h = adjusted_mu[h]
        sig_h = adjusted_sigma[h]
        windows.append(PurchaseWindow(
            horizon=h,
            label=window_labels.get(h, f"M{h}"),
            tons=qty,
            expected_price=mu_h,
            price_low=max(1.0, mu_h - 2 * sig_h),
            price_high=mu_h + 2 * sig_h,
            cost_expected=qty * mu_h,
            cost_worst_case=qty * (mu_h + 2 * sig_h),
        ))

    # Reconcile rounding: any leftover tons go to the largest existing window
    if not windows:
        # All allocation rounded away — emergency LUMP_SUM at spot.
        windows.append(PurchaseWindow(
            horizon=1, label="SPOT", tons=total_tons,
            expected_price=float(current_price),
            price_low=float(current_price), price_high=float(current_price),
            cost_expected=total_tons * float(current_price),
            cost_worst_case=total_tons * float(current_price),
        ))
    allocated = sum(w.tons for w in windows)
    diff = total_tons - allocated
    if diff != 0:
        anchor = max(windows, key=lambda w: w.tons)
        anchor.tons += diff
        anchor.cost_expected = anchor.tons * anchor.expected_price
        anchor.cost_worst_case = anchor.tons * anchor.price_high

    expected_savings = cost_all_now - expected_cost
    # "Worst case" = the CVaR tail (avg cost in the worst alpha% of paths),
    # consistent with the CVaR objective the optimizer minimises. The single
    # max-path cost is kept only as a diagnostic ('max_path_cost'). Using
    # np.max here previously reported a far more extreme number than the engine
    # actually optimises against. (#3)
    max_path_cost = float(np.max(realized_costs))
    worst_case_cost = cvar_cost
    worst_case_savings = cost_all_now - worst_case_cost

    # ---- Strategy label from realized allocation across horizons ----
    # SPOT is treated as horizon=0 for centroid math; LUMP_SUM names extreme
    # concentration regardless of which end.
    centroid_num = spot_fraction * 0 + sum(
        f * h for f, h in zip(horizon_fractions, purchase_windows)
    )
    centroid_den = spot_fraction + float(horizon_fractions.sum())
    centroid = centroid_num / centroid_den if centroid_den > 0 else 0.0
    max_frac = max([spot_fraction] + [float(f) for f in horizon_fractions])
    midpoint = (0 + purchase_windows[-1]) / 2
    if max_frac > 0.85:
        strategy = "LUMP_SUM" if centroid <= midpoint else "LUMP_BACK"
    elif centroid < midpoint * 0.67:
        strategy = "FRONT_LOAD"
    elif centroid > midpoint * 1.33:
        strategy = "BACK_LOAD"
    else:
        strategy = "BALANCED"
    logger.debug(
        "Strategy=%s (centroid=%.2f midpoint=%.2f max_frac=%.2f)",
        strategy, centroid, midpoint, max_frac,
    )

    # Reasoning
    parts = []
    if spot_fraction > 0.3:
        parts.append(f"CVaR optimum allocates {spot_fraction*100:.0f}% at spot")
    if confidence_multiplier > 1.0:
        parts.append(f"Regime uncertain: bands widened {confidence_multiplier:.1f}x")
    if volatility_multiplier > 1.0:
        parts.append(f"EPU elevated: volatility amplified {volatility_multiplier:.1f}x")
    if front_load_bias > 0.1:
        parts.append("Drivers bullish: front-loading prior")
    elif front_load_bias < -0.1:
        parts.append("Drivers bearish: back-loading prior")
    if not parts:
        parts.append("Standard allocation based on Sybilion forecast bands")
    if alloc_cons.binding_reasons:
        parts.extend(alloc_cons.binding_reasons)
    # Surface solver degradation in the reasoning so a coarse-candidate result
    # is never presented as a true SLSQP optimum (#17).
    if not _HAVE_SCIPY:
        parts.append(
            "NOTE: scipy unavailable -- result is a coarse best-candidate heuristic, "
            "not an SLSQP-refined optimum"
        )
    elif "SLSQP" not in solver_status:
        parts.append(f"NOTE: SLSQP did not run/refine ({solver_status})")

    return ProcurementPlan(
        total_tons=total_tons,
        windows=windows,
        total_cost_expected=expected_cost,
        total_cost_worst_case=worst_case_cost,
        cost_if_all_now=cost_all_now,
        expected_savings=expected_savings,
        worst_case_savings=worst_case_savings,
        strategy=strategy,
        reasoning="; ".join(parts),
        diagnostics={
            "solver": solver_status,
            "scipy_available": _HAVE_SCIPY,
            "max_path_cost": max_path_cost,
            "cvar_cost": cvar_cost,
            "cvar_alpha": cvar_alpha,
            "seed": int(seed),
            "mc_floor_fraction": floor_fraction,
        },
    )
