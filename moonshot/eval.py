"""Shared evaluation module for the prediction-moonshot night (task F2).

Contents
--------
(a) Expanding-window walk-forward splitters with purge/embargo = h
    - daily protocol:   min_train=1000, step=5,  h in {1, 5, 21}
    - monthly protocol: min_train=60,   step=1,  h in {1, 3, 6}
(b) Metrics: pinball loss, CRPS (quantile approximation), MASE vs seasonal
    naive, QLIKE (Patton 2011), empirical coverage of 80%/90% bands.
(c) Diebold-Mariano test with Newey-West HAC long-run variance and the
    Harvey-Leybourne-Newbold (1997) small-sample correction (Student-t, T-1 df).
(d) Benjamini-Hochberg FDR helper for the G4 multiple-testing ledger.
(e) Leakage asserts: no future timestamps in features at the forecast origin.

Conventions
-----------
* Losses are "smaller is better" everywhere. DM is run on POINTWISE loss
  series (one loss per evaluation origin), never on aggregated numbers.
* Pinball loss here matches ``utilsforecast.losses.quantile_loss``:
      L_tau(y, q) = tau * (y - q)          if y >= q
                  = (1 - tau) * (q - y)     otherwise
  and CRPS uses the standard quantile-average approximation
      CRPS ~= (2 / K) * sum_k pinball_{tau_k}
  (equals 2 * utilsforecast ``mqloss``). Cross-checked in test_eval.py.
* Splits are index-based. ``origin`` is the index of the LAST observation
  known at decision time; the test target sits at ``origin + horizon``.
  Supervised feature/label pairs built inside the training window must use
  feature-origins <= ``origin - horizon`` (the purge/embargo), exposed as
  ``supervised_feature_end``.

References
----------
Diebold & Mariano (1995), JBES 13:253-263.
Harvey, Leybourne & Newbold (1997), IJF 13:281-291.
Newey & West (1987); Bartlett-kernel HAC.
Patton (2011), "Volatility forecast comparison using imperfect volatility
proxies", J. Econometrics 160:246-256 (QLIKE).
Benjamini & Hochberg (1995), JRSS-B 57:289-300.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Iterator, List, Mapping, Optional, Sequence, Union

import numpy as np
from scipy import stats as _sstats


# ---------------------------------------------------------------------------
# (e) Leakage guards  (defined first: the splitter self-checks with them)
# ---------------------------------------------------------------------------


class LeakageError(AssertionError):
    """Raised when a feature/label uses information not available at origin."""


def assert_features_at_origin(feature_times: Sequence, origin_time) -> None:
    """Assert every timestamp used to build features is <= the forecast origin.

    ``feature_times`` may be ints, floats, datetimes, or numpy datetime64 —
    anything mutually comparable with ``origin_time``.
    """
    arr = np.asarray(feature_times)
    if arr.size == 0:
        return
    bad = arr[arr > origin_time]
    if bad.size > 0:
        raise LeakageError(
            f"{bad.size} feature timestamp(s) lie after the forecast origin "
            f"{origin_time!r}; first offender: {bad.flat[0]!r}. "
            "Features must be known at decision time (iron rule 2)."
        )


def assert_no_test_leakage(
    train_times: Sequence, test_time, horizon: int = 1
) -> None:
    """Assert the training window ends strictly before the test target.

    For index-based series this means max(train) + horizon <= test_time,
    i.e. the test observation is at least ``horizon`` steps past the last
    training observation (no overlap of h-step-ahead label windows).
    """
    arr = np.asarray(train_times)
    if arr.size == 0:
        return
    last_train = arr.max()
    try:
        gap_ok = bool(last_train + horizon <= test_time)
    except TypeError:
        # datetimes: fall back to strict ordering only
        gap_ok = bool(last_train < test_time)
    if not gap_ok:
        raise LeakageError(
            f"training window (last={last_train!r}) is not embargoed "
            f"{horizon} step(s) before test target {test_time!r}."
        )


# ---------------------------------------------------------------------------
# (a) Walk-forward splitters
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WalkForwardSplit:
    """One expanding-window walk-forward fold.

    Attributes
    ----------
    origin : int
        Index of the last observation known at decision time. Everything at
        indices ``0..origin`` (inclusive) may be used for fitting / features.
    horizon : int
        Forecast horizon h in steps.
    test_index : int
        Index of the target observation: ``origin + horizon``.
    supervised_feature_end : int
        Purge/embargo boundary (= ``origin - horizon``). When building
        supervised (feature@t -> label@t+h) pairs INSIDE the training window,
        the feature-origin t must satisfy ``t <= supervised_feature_end`` so
        that its label ``t + h`` is still <= ``origin``. Using later feature
        origins would require labels beyond the training window (leakage).
    """

    origin: int
    horizon: int
    test_index: int
    supervised_feature_end: int

    @property
    def train_indices(self) -> np.ndarray:
        """All observation indices available at decision time (0..origin)."""
        return np.arange(0, self.origin + 1)


def validate_split(split: WalkForwardSplit, n: int) -> None:
    """Structural leakage check for a single fold. Raises LeakageError."""
    if split.test_index != split.origin + split.horizon:
        raise LeakageError(
            f"test_index {split.test_index} != origin {split.origin} + "
            f"horizon {split.horizon}"
        )
    if split.test_index >= n:
        raise LeakageError(f"test_index {split.test_index} out of range n={n}")
    if split.supervised_feature_end != split.origin - split.horizon:
        raise LeakageError("supervised_feature_end must equal origin - horizon")
    assert_no_test_leakage(split.train_indices, split.test_index, split.horizon)


def walk_forward_splits(
    n: int,
    min_train: int,
    step: int,
    horizon: int,
) -> Iterator[WalkForwardSplit]:
    """Expanding-window walk-forward splits with purge/embargo = horizon.

    Parameters
    ----------
    n : total number of observations in the series.
    min_train : minimum observations in the first training window.
    step : re-forecast every ``step`` observations.
    horizon : forecast horizon h (target at origin + h).

    Yields
    ------
    WalkForwardSplit, origins at ``min_train - 1, min_train - 1 + step, ...``
    while ``origin + horizon <= n - 1``.
    """
    if min_train < 2:
        raise ValueError("min_train must be >= 2")
    if step < 1:
        raise ValueError("step must be >= 1")
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    origin = min_train - 1
    while origin + horizon <= n - 1:
        split = WalkForwardSplit(
            origin=origin,
            horizon=horizon,
            test_index=origin + horizon,
            supervised_feature_end=origin - horizon,
        )
        validate_split(split, n)
        yield split
        origin += step


DAILY_HORIZONS = (1, 5, 21)
MONTHLY_HORIZONS = (1, 3, 6)


def daily_splits(n: int, horizon: int) -> List[WalkForwardSplit]:
    """Daily protocol (RESEARCH_INPUTS.md split protocol):
    expanding window, min_train=1000, step=5, h in {1, 5, 21}."""
    if horizon not in DAILY_HORIZONS:
        raise ValueError(f"daily horizon must be one of {DAILY_HORIZONS}")
    return list(walk_forward_splits(n, min_train=1000, step=5, horizon=horizon))


def monthly_splits(n: int, horizon: int) -> List[WalkForwardSplit]:
    """Monthly protocol: expanding window, min_train=60, step=1, h in {1,3,6}."""
    if horizon not in MONTHLY_HORIZONS:
        raise ValueError(f"monthly horizon must be one of {MONTHLY_HORIZONS}")
    return list(walk_forward_splits(n, min_train=60, step=1, horizon=horizon))


# ---------------------------------------------------------------------------
# (b) Metrics — all "smaller is better", all support pointwise output
# ---------------------------------------------------------------------------


def pinball_loss(
    y_true,
    y_pred,
    tau: float,
    pointwise: bool = False,
):
    """Pinball (quantile) loss at level ``tau`` in (0, 1).

    L_tau(y, q) = tau*(y-q) if y >= q else (1-tau)*(q-y).
    Matches ``utilsforecast.losses.quantile_loss``.
    """
    if not 0.0 < tau < 1.0:
        raise ValueError("tau must be in (0, 1)")
    y = np.asarray(y_true, dtype=float)
    q = np.asarray(y_pred, dtype=float)
    diff = y - q
    loss = np.maximum(tau * diff, (tau - 1.0) * diff)
    return loss if pointwise else float(np.mean(loss))


def crps_quantile(
    y_true,
    quantile_preds: Union[Mapping[float, Sequence], np.ndarray],
    taus: Optional[Sequence[float]] = None,
    pointwise: bool = False,
):
    """CRPS via the quantile-average approximation.

    CRPS(F, y) ~= (2 / K) * sum_k L_{tau_k}(y, q_{tau_k})
    (= 2 * utilsforecast ``mqloss``). Exact as the tau grid gets dense.

    Parameters
    ----------
    y_true : (T,) realized values.
    quantile_preds : either a mapping {tau: (T,) predictions} or a (T, K)
        array whose columns line up with ``taus``.
    taus : required iff ``quantile_preds`` is an array.
    """
    y = np.asarray(y_true, dtype=float)
    if isinstance(quantile_preds, Mapping):
        taus_arr = np.array(sorted(quantile_preds.keys()), dtype=float)
        qmat = np.column_stack(
            [np.asarray(quantile_preds[t], dtype=float) for t in taus_arr]
        )
    else:
        if taus is None:
            raise ValueError("taus required when quantile_preds is an array")
        taus_arr = np.asarray(taus, dtype=float)
        qmat = np.asarray(quantile_preds, dtype=float)
        if qmat.ndim != 2 or qmat.shape[1] != taus_arr.size:
            raise ValueError("quantile_preds must be (T, K) matching taus")
    if np.any(taus_arr <= 0.0) or np.any(taus_arr >= 1.0):
        raise ValueError("all taus must be in (0, 1)")

    diff = y[:, None] - qmat  # (T, K)
    pin = np.maximum(taus_arr[None, :] * diff, (taus_arr[None, :] - 1.0) * diff)
    crps_t = 2.0 * pin.mean(axis=1)  # (T,)
    return crps_t if pointwise else float(np.mean(crps_t))


def mase_scale(y_train, season_length: int = 1) -> float:
    """In-sample MAE of the seasonal-naive forecast on the TRAINING window.

    scale = mean_t |y_t - y_{t-m}|, t = m..T-1. This is the MASE denominator
    (Hyndman & Koehler 2006). ``season_length=1`` gives the plain naive scale.
    """
    tr = np.asarray(y_train, dtype=float)
    m = int(season_length)
    if m < 1:
        raise ValueError("season_length must be >= 1")
    if tr.size <= m:
        raise ValueError("y_train must be longer than season_length")
    scale = float(np.mean(np.abs(tr[m:] - tr[:-m])))
    if scale == 0.0:
        raise ValueError("degenerate training series: seasonal-naive MAE is 0")
    return scale


def mase(y_true, y_pred, y_train, season_length: int = 1) -> float:
    """Mean Absolute Scaled Error vs the seasonal naive (in-sample scale).

    MASE < 1 means the forecast beats the seasonal-naive one-step in-sample
    MAE of the training window. G2 gate: MASE < 0.98 on >= 100 eval points.
    """
    y = np.asarray(y_true, dtype=float)
    f = np.asarray(y_pred, dtype=float)
    return float(np.mean(np.abs(y - f))) / mase_scale(y_train, season_length)


def qlike(
    realized,
    forecast,
    pointwise: bool = False,
):
    """QLIKE loss (Patton 2011, non-negative form) for variance forecasts.

    L(r, f) = r/f - ln(r/f) - 1, with r = realized variance proxy and
    f = forecast variance. Zero iff f == r; robust to noisy proxies.
    Both inputs must be strictly positive (variances, not returns).
    """
    r = np.asarray(realized, dtype=float)
    f = np.asarray(forecast, dtype=float)
    if np.any(r <= 0.0) or np.any(f <= 0.0):
        raise ValueError("QLIKE requires strictly positive variances")
    ratio = r / f
    loss = ratio - np.log(ratio) - 1.0
    return loss if pointwise else float(np.mean(loss))


def empirical_coverage(y_true, lower, upper) -> float:
    """Fraction of realizations inside [lower, upper] (closed interval)."""
    y = np.asarray(y_true, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    return float(np.mean((y >= lo) & (y <= hi)))


def band_coverage(
    y_true,
    quantile_preds: Mapping[float, Sequence],
    levels: Sequence[float] = (0.8, 0.9),
) -> Dict[float, float]:
    """Empirical coverage of central prediction bands.

    For level L the band is [q_{(1-L)/2}, q_{1-(1-L)/2}]; the default levels
    0.8 / 0.9 use (q10, q90) and (q05, q95). Quantile keys are matched with
    tolerance 1e-9. Nominal coverage = L; report empirical - nominal per G-gates.
    """
    keys = np.array(sorted(quantile_preds.keys()), dtype=float)

    def _get(tau: float):
        idx = np.argmin(np.abs(keys - tau))
        if abs(keys[idx] - tau) > 1e-9:
            raise KeyError(f"quantile {tau} not found in predictions ({keys})")
        return quantile_preds[keys[idx]]

    out: Dict[float, float] = {}
    for level in levels:
        alpha = (1.0 - level) / 2.0
        out[level] = empirical_coverage(y_true, _get(alpha), _get(1.0 - alpha))
    return out


# ---------------------------------------------------------------------------
# (c) Diebold-Mariano with Newey-West HAC + Harvey-Leybourne-Newbold
# ---------------------------------------------------------------------------


def newey_west_lrv(d: np.ndarray, max_lag: int) -> float:
    """Newey-West (Bartlett kernel) long-run variance of a series' mean.

    lrv = gamma_0 + 2 * sum_{j=1..L} (1 - j/(L+1)) * gamma_j,
    gamma_j = (1/T) * sum_{t=j..T-1} (d_t - dbar)(d_{t-j} - dbar).

    ``max_lag = 0`` reduces to the plain (population) variance. All gammas
    divide by T (standard HAC convention).
    """
    d = np.asarray(d, dtype=float)
    T = d.size
    if T < 2:
        raise ValueError("need at least 2 observations")
    max_lag = int(max_lag)
    if max_lag < 0:
        raise ValueError("max_lag must be >= 0")
    max_lag = min(max_lag, T - 1)
    dd = d - d.mean()
    gamma0 = float(np.dot(dd, dd)) / T
    lrv = gamma0
    for j in range(1, max_lag + 1):
        gamma_j = float(np.dot(dd[j:], dd[:-j])) / T
        weight = 1.0 - j / (max_lag + 1.0)
        lrv += 2.0 * weight * gamma_j
    return max(lrv, 0.0)


@dataclass(frozen=True)
class DMResult:
    statistic: float          # HLN-corrected DM statistic (if enabled)
    p_value: float            # from Student-t(T-1) if HLN, else N(0,1)
    statistic_uncorrected: float
    mean_d: float             # mean(loss_a - loss_b); negative => a better
    se_hac: float
    n: int
    horizon: int
    max_lag: int
    alternative: str
    harvey_correction: bool
    df: Optional[int] = None  # t degrees of freedom when HLN applied


def diebold_mariano(
    loss_a,
    loss_b,
    horizon: int = 1,
    alternative: str = "two-sided",
    harvey_correction: bool = True,
    max_lag: Optional[int] = None,
) -> DMResult:
    """Diebold-Mariano equal-predictive-accuracy test on pointwise losses.

    d_t = loss_a[t] - loss_b[t]; H0: E[d_t] = 0.
    DM = mean(d) / sqrt(lrv / T) with Newey-West (Bartlett) HAC long-run
    variance, truncation lag = horizon - 1 by default (DM 1995 convention
    for h-step-ahead forecasts; override with ``max_lag``).

    Harvey-Leybourne-Newbold (1997) small-sample correction:
        DM* = DM * sqrt( (T + 1 - 2h + h(h-1)/T) / T )
    with p-values from Student-t with T-1 degrees of freedom.

    alternative:
        "two-sided" — a and b differ
        "less"      — a has LOWER loss than b (a better); use for G3 one-sided
        "greater"   — a has higher loss than b
    """
    if alternative not in ("two-sided", "less", "greater"):
        raise ValueError("alternative must be 'two-sided', 'less' or 'greater'")
    a = np.asarray(loss_a, dtype=float)
    b = np.asarray(loss_b, dtype=float)
    if a.shape != b.shape or a.ndim != 1:
        raise ValueError("loss_a and loss_b must be 1-D arrays of equal length")
    d = a - b
    T = d.size
    if T < 3:
        raise ValueError("need at least 3 loss differentials")
    h = int(horizon)
    if h < 1:
        raise ValueError("horizon must be >= 1")
    lag = (h - 1) if max_lag is None else int(max_lag)

    mean_d = float(d.mean())
    lrv = newey_west_lrv(d, lag)
    se = math.sqrt(lrv / T)

    if se == 0.0:
        # degenerate: identical losses (or constant differential of 0 spread)
        stat_unc = 0.0 if mean_d == 0.0 else math.copysign(float("inf"), mean_d)
    else:
        stat_unc = mean_d / se

    if harvey_correction:
        # (T + 1 - 2h + h(h-1)/T) / T == (T-h)(T-h+1) / T^2, which is <= 0
        # for h in {T, T+1} and meaningless for h > T: require h < T.
        if h >= T:
            raise ValueError(
                f"HLN correction requires horizon h < n losses (h={h}, T={T})"
            )
        inside = (T + 1 - 2 * h + h * (h - 1) / T) / T
        stat = stat_unc * math.sqrt(inside)
        df: Optional[int] = T - 1
        if math.isinf(stat):
            cdf = 0.0 if stat < 0 else 1.0
        else:
            cdf = float(_sstats.t.cdf(stat, df))
    else:
        stat = stat_unc
        df = None
        if math.isinf(stat):
            cdf = 0.0 if stat < 0 else 1.0
        else:
            cdf = float(_sstats.norm.cdf(stat))

    if alternative == "two-sided":
        p = 2.0 * min(cdf, 1.0 - cdf)
    elif alternative == "less":
        p = cdf
    else:  # greater
        p = 1.0 - cdf
    p = min(max(p, 0.0), 1.0)

    return DMResult(
        statistic=stat,
        p_value=p,
        statistic_uncorrected=stat_unc,
        mean_d=mean_d,
        se_hac=se,
        n=T,
        horizon=h,
        max_lag=lag,
        alternative=alternative,
        harvey_correction=harvey_correction,
        df=df,
    )


# ---------------------------------------------------------------------------
# (d) Benjamini-Hochberg helper for the G4 ledger
# ---------------------------------------------------------------------------


def benjamini_hochberg(p_values, q: float = 0.10):
    """Benjamini-Hochberg step-up FDR control over the FULL hypothesis ledger.

    Parameters
    ----------
    p_values : sequence of raw p-values — one per hypothesis EVER tested
        (include failures; dropping losers silently = p-hacking, see
        RESEARCH_INPUTS.md pitfall 5). NaNs are treated as p=1.0 (never
        rejected) but still count toward m.
    q : target false-discovery rate (G3/G4 use q = 0.10).

    Returns
    -------
    (reject, p_adjusted) : boolean array + BH-adjusted p-values, both in the
        input order. reject[i] is True iff hypothesis i survives at level q.
        p_adjusted[i] = min_{j >= rank(i)} m * p_(j) / j  (monotone).
    """
    p = np.asarray(p_values, dtype=float)
    if p.ndim != 1 or p.size == 0:
        raise ValueError("p_values must be a non-empty 1-D sequence")
    if not 0.0 < q < 1.0:
        raise ValueError("q must be in (0, 1)")
    p_eff = np.where(np.isnan(p), 1.0, p)
    if np.any((p_eff < 0.0) | (p_eff > 1.0)):
        raise ValueError("p-values must lie in [0, 1]")

    m = p_eff.size
    order = np.argsort(p_eff, kind="stable")
    ranked = p_eff[order]
    # adjusted p: m * p_(i) / i, then enforce monotonicity from the right
    adj = ranked * m / np.arange(1, m + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)

    # step-up rejection: largest i with p_(i) <= i/m * q; reject all <= i
    thresh = np.arange(1, m + 1) / m * q
    below = ranked <= thresh
    reject_ranked = np.zeros(m, dtype=bool)
    if below.any():
        k = int(np.max(np.nonzero(below)[0]))
        reject_ranked[: k + 1] = True

    reject = np.empty(m, dtype=bool)
    p_adjusted = np.empty(m, dtype=float)
    reject[order] = reject_ranked
    p_adjusted[order] = adj
    return reject, p_adjusted
