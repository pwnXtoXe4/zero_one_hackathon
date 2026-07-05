"""Exp #9 - g5bc-overlay-sizing (iteration 3, queue items 3+4 in ONE shared harness).

FRAMING: ENGINEERING QA / composition round - NOT booked alpha.
  - No E2 vol model earned G5 (Exp #4: nothing beats EWMA(0.94)); the E3
    conformal wrap is sub-effect-floor plumbing (Exp #6). G5-C therefore ships
    as wiring QA with measured cost/CVaR95 deltas, not as a skill claim.
  - The E6 regime overlay ships in its skeptic-CORRECTED form (Skeptic
    V-iter2): rolling-504d recency base rate as the DEFAULT band-width
    modulator; PSY flag@cv95 + trailing-21d-return sign ONLY as a RED
    episode-persistence latch. NEVER marketed as bubble early-warning.
  - Known power problem: PSY flags sit at origin on ~1.1% of daily fold
    origins; expect ~0-2 latched windows out of 23. Report honestly.

Windows: the src/backtest_e2e.py grid - monthly eu_ets_monthly_prices.json
(134 real closes 2015-04..2026-05, Exp #0 provenance), warmup=60, step=3,
full h=6 realization required -> eval indices 60..126 step 3 = 23 windows
(2020-04..2025-10).

Engine: hardening worktree carbonedge @5d87b56 (uncovered-tons charge in
_realized_cost_for_plan + FREEZE semantics = MANDATORY G5 cost accounting),
asymptotic PSY runtime switch, optimizer n_paths=4000, seed=42, tons=1e6.
Repro guard: hardening run_backtest(naive, warmup=60, step=3) per-window
realized agent costs must match this harness's base arm exactly on the 23
common windows BEFORE any overlay arm is scored.

Arms (buy_now + base computed and printed FIRST - iron rule 3):
  buy_now  : 100% at spot (G5 baseline)
  base     : current static band feed (make_random_walk_forecast: RW-drift
             mean, trailing-24m Gaussian z80 bands)
  B        : base bands, log-spread x(1+p_rec) + RED latch (G5-B)
  C_ewma   : RW-drift mean, bands from EWMA(0.94) daily variance (G5-C)
  C_conf   : split-conformal RW band feed (exp006 keeper) (G5-C)
  BC       : C_conf bands x(1+p_rec) + RED latch (composed)

Daily signals (data/moonshot/daily_drivers.parquet::eua_settle, all strictly
at-origin): endpoint BSADF (exp007 kernel, verbatim copy - skeptic-verified
against statsmodels to 1.4e-14), tail=504, min_window=45, cv95 from the
2000-sim RW Monte-Carlo (seed 42, exp007 convention); p_rec = Laplace
(k+1)/(n+2) base rate of "episode within 21d" over the 504 most recent
RESOLVED daily labels (embargo 21d); trailing-21d log return sign.

Inference: per-ton realized window cost through moonshot/eval.py
diebold_mariano (one-sided 'less', horizon=2 fold units, HLN, t(T-1)).
G5 gates per RESEARCH_INPUTS: (a) mean saving vs buy-now > 0.10 EUR/t
(0.20 stricter cell also quoted), (b) CVaR95(cost/t) <= buy-now x 1.01,
(c) win-rate >= 55%. No untouched 12-month holdout remains (series ends
2026-05) - flagged, not silently skipped.

Run:  PYTHONHASHSEED=0 python -m moonshot.experiments.exp009_g5bc_overlay_sizing
(PYTHONHASHSEED=0 is REQUIRED: the hardening _seed_driver_monitor seeds
per-date RNGs from hash(str) which is salted otherwise.)
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------------------
# Path setup: hardening carbonedge FIRST, main repo (moonshot.eval) second.
# ---------------------------------------------------------------------------
HARDENING = Path("C:/Users/masho/AppData/Local/Temp/claude/hardening_repro")
REPO = Path(__file__).resolve().parents[2]

if os.environ.get("PYTHONHASHSEED") != "0":
    raise SystemExit("Launch with PYTHONHASHSEED=0 (driver-monitor seeding uses hash(str)).")

sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HARDENING))

import carbonedge  # noqa: E402

assert Path(carbonedge.__file__).resolve().is_relative_to(HARDENING), (
    f"carbonedge resolved to {carbonedge.__file__}, not the hardening worktree"
)

import carbonedge.decision_agent as _da  # noqa: E402
from carbonedge.backtest import (  # noqa: E402
    _build_regime_monitor,
    _realized_cost_for_plan,
    _realized_prices_by_horizon,
    _seed_driver_monitor,
    run_backtest,
)
from carbonedge.config import COMPANY_PROFILE  # noqa: E402
from carbonedge.decision_agent import run_decision_agent  # noqa: E402
from carbonedge.enhancement import psy_bubble as _psy  # noqa: E402
from carbonedge.forecast_baselines import _Z_80, make_random_walk_forecast  # noqa: E402
from carbonedge.mac_curve import build_mac_curve  # noqa: E402
from carbonedge.procurement.optimizer import (  # noqa: E402
    ProcurementPlan,
    PurchaseWindow,
    optimize_procurement as _opt,
)
from carbonedge.sybilion_client import ForecastResult  # noqa: E402

from moonshot.eval import diebold_mariano  # noqa: E402

assert Path(sys.modules["moonshot.eval"].__file__).resolve().is_relative_to(REPO)

# ---------------------------------------------------------------------------
# Config (pre-registered in experiments.jsonl "G5/exp009" BEFORE this run)
# ---------------------------------------------------------------------------
PRICES_FILE = REPO / "eu_ets_monthly_prices.json"
DRIVERS = REPO / "data/moonshot/daily_drivers.parquet"
OUT_JSON = REPO / "moonshot/experiments/exp009_results.json"

WARMUP = 60          # src/backtest_e2e.py window grid
STEP = 3
HMAX = 6
TONS = 1_000_000
SEED = 42
N_PATHS = 4000       # same speed knob as scripts/run_savings_backtest.py
TAIL = 504           # exp007 PSY conventions
H_DAYS = 21
N_SIM = 2000
CV95_REGISTERED = 0.633   # exp007 landed value (sanity assert, tol 1e-3)
DM_HORIZON = 2       # fold units: 6-mo realization overlap / 3-mo step
EWMA_LAMBDA = 0.94
EWMA_INIT_WIN = 21   # exp004 ewma_var init = mean of first 21 squared returns
DAYS_PER_MONTH = 21


def _fast_opt(*a, **k):
    k.setdefault("n_paths", N_PATHS)
    return _opt(*a, **k)


_da.optimize_procurement = _fast_opt


# ---------------------------------------------------------------------------
# PSY kernel - VERBATIM copy of exp007_regime_overlay.py (skeptic-verified
# vs statsmodels adfuller to 1.4e-14; not re-derived here).
# ---------------------------------------------------------------------------

def psy_min_window(T: int) -> int:
    return int(np.floor(T * (0.01 + 1.8 / np.sqrt(T))))


def bsadf_endpoint(window: np.ndarray, min_window: int) -> float:
    y = np.asarray(window, dtype=np.float64)
    y = y - y.mean()
    L = y.size
    if L < min_window:
        return float("nan")
    x = y[:-1]
    z = np.diff(y)

    def suf(a):
        return np.cumsum(a[::-1])[::-1]

    Sx, Sz = suf(x), suf(z)
    Sxx, Szz, Sxz = suf(x * x), suf(z * z), suf(x * z)
    starts = np.arange(0, L - min_window + 1)
    n = (L - 1) - starts
    Sx_, Sz_ = Sx[starts], Sz[starts]
    Sxx_c = Sxx[starts] - Sx_ * Sx_ / n
    Szz_c = Szz[starts] - Sz_ * Sz_ / n
    Sxz_c = Sxz[starts] - Sx_ * Sz_ / n
    with np.errstate(divide="ignore", invalid="ignore"):
        b = Sxz_c / Sxx_c
        rss = Szz_c - b * Sxz_c
        sigma2 = rss / (n - 2)
        sigma2 = np.where(sigma2 <= 0, 1e-10, sigma2)
        var_b = np.maximum(sigma2 / Sxx_c, 1e-15)
        t = b / np.sqrt(var_b)
    t = np.where(np.isfinite(t), t, -999.0)
    return float(np.max(t))


def rolling_bsadf(logp: np.ndarray, tail: int, min_window: int) -> np.ndarray:
    T = logp.size
    out = np.full(T, np.nan)
    for t in range(tail - 1, T):
        out[t] = bsadf_endpoint(logp[t - tail + 1: t + 1], min_window)
    return out


def bootstrap_cv95(tail: int, min_window: int, n_sim: int, seed: int) -> float:
    rng = np.random.RandomState(seed)
    stats = np.empty(n_sim)
    for i in range(n_sim):
        rw = np.cumsum(rng.randn(tail))
        stats[i] = bsadf_endpoint(rw, min_window)
    return float(np.percentile(stats, 95.0))


def laplace(k: float, n: float) -> float:
    return (k + 1.0) / (n + 2.0)


# ---------------------------------------------------------------------------
# Daily signal block (all features strictly at-origin)
# ---------------------------------------------------------------------------

def build_daily_signals():
    import pandas as pd

    df = pd.read_parquet(DRIVERS)
    dates = pd.DatetimeIndex(df.index if df.index.dtype.kind == "M" else pd.to_datetime(df["date"]))
    settle = np.asarray(df["eua_settle"], dtype=float)
    assert np.all(settle > 0) and settle.size > 2000
    logp = np.log(settle)

    mw = psy_min_window(TAIL)
    cv95 = bootstrap_cv95(TAIL, mw, N_SIM, SEED)
    assert abs(cv95 - CV95_REGISTERED) < 1e-3, f"cv95 drifted: {cv95} vs {CV95_REGISTERED}"

    t0 = time.time()
    bsadf = rolling_bsadf(logp, TAIL, mw)
    flag = np.where(np.isnan(bsadf), False, bsadf > cv95)

    # Resolved labels: Y_s = any flag in (s, s+H]; defined for s+H < T and
    # s >= TAIL-1 (flags undefined before). Known at s+H (embargo H at origin).
    T = logp.size
    Y = np.zeros(T, dtype=bool)
    y_ok = np.zeros(T, dtype=bool)
    for s in range(TAIL - 1, T - H_DAYS):
        Y[s] = bool(flag[s + 1: s + H_DAYS + 1].any())
        y_ok[s] = True

    # p_rec[t]: Laplace base rate over the TAIL most recent RESOLVED labels
    # (s <= t - H). ret21[t]: trailing 21-trading-day log return.
    p_rec = np.full(T, np.nan)
    ret21 = np.full(T, np.nan)
    for t in range(TAIL - 1 + H_DAYS, T):
        s_hi = t - H_DAYS
        s_lo = max(TAIL - 1, s_hi - TAIL + 1)
        mask = y_ok[s_lo: s_hi + 1]
        n = int(mask.sum())
        k = int(Y[s_lo: s_hi + 1][mask].sum())
        p_rec[t] = laplace(k, n)
        if t >= H_DAYS:
            ret21[t] = logp[t] - logp[t - H_DAYS]

    print(f"[signals] {T} trading days, mw={mw}, cv95={cv95:.4f}, "
          f"flag days={int(flag.sum())} ({flag.mean()*100:.2f}%), "
          f"bsadf wall={time.time()-t0:.1f}s")
    return dates, flag, p_rec, ret21


def daily_index_at_month_end(dates, eval_date: str) -> int:
    """Last daily trading index <= the END of eval_date's month.

    Monthly closes are dated at month START by convention but ARE the close
    of that month -> decision time = last trading day of the month.
    """
    import pandas as pd

    d = pd.Timestamp(eval_date)
    month_end = (d + pd.offsets.MonthEnd(0)) if d.day != 1 else (d + pd.offsets.MonthEnd(1))
    idx = int(np.searchsorted(dates.values, np.datetime64(month_end), side="right")) - 1
    assert idx >= 0, f"no daily data before {month_end}"
    gap = (month_end - dates[idx]).days
    assert gap <= 7, f"daily/monthly misalignment at {eval_date}: gap {gap}d"
    return idx


# ---------------------------------------------------------------------------
# Forecast feeds (per arm)
# ---------------------------------------------------------------------------

def widen_bands(fc: ForecastResult, p: float) -> ForecastResult:
    """B overlay default modulator: log-spread x (1 + p_rec)."""
    out = ForecastResult(target_name=fc.target_name + f"_widen{p:.3f}")
    out.current_value = fc.current_value
    out.backtest_accuracy = fc.backtest_accuracy
    for h, fp in fc.forecast_points.items():
        v = fp["value"]
        lo = v * (fp["low"] / v) ** (1.0 + p)
        hi = v * (fp["high"] / v) ** (1.0 + p)
        out.forecast_points[h] = {"value": v, "low": round(lo, 4), "high": round(hi, 4)}
    return out


def forecast_ewma(past_prices, spot: float, sigma_daily: float) -> ForecastResult:
    """C_ewma: RW-drift(24m) mean; Gaussian bands from EWMA(0.94) daily vol."""
    base = make_random_walk_forecast(past_prices, spot, [1, 3, 6])
    out = ForecastResult(target_name="c_ewma")
    out.current_value = base.current_value
    out.backtest_accuracy = base.backtest_accuracy
    for h, fp in base.forecast_points.items():
        v = fp["value"]
        spread = _Z_80 * math.sqrt(DAYS_PER_MONTH * h) * sigma_daily
        out.forecast_points[h] = {
            "value": v,
            "low": round(v * math.exp(-spread), 4),
            "high": round(v * math.exp(+spread), 4),
        }
    return out


def forecast_conformal(monthly_prices: np.ndarray, eval_idx: int) -> ForecastResult:
    """C_conf: split-conformal RW feed (exp006 keeper), monthly h-step
    residuals e_i = log P[i+h] - log P[i], i + h <= eval_idx, (n+1)-adjusted
    order statistics at tau = 0.10 / 0.50 / 0.90."""
    ly = np.log(monthly_prices[: eval_idx + 1])
    spot = float(monthly_prices[eval_idx])
    out = ForecastResult(target_name="c_conf")
    out.current_value = spot
    out.backtest_accuracy = 10.0
    for h in (1, 3, 6):
        e = ly[h:] - ly[:-h]
        n = e.size
        assert n >= 30
        es = np.sort(e)
        q = {}
        for tau in (0.10, 0.50, 0.90):
            k = math.floor((n + 1) * tau) if tau < 0.5 else math.ceil((n + 1) * tau)
            k = min(max(k, 1), n)
            q[tau] = es[k - 1]
        out.forecast_points[h] = {
            "value": round(spot * math.exp(q[0.50]), 4),
            "low": round(spot * math.exp(q[0.10]), 4),
            "high": round(spot * math.exp(q[0.90]), 4),
        }
    return out


def ewma_sigma_series(daily_settle: np.ndarray) -> np.ndarray:
    """exp004 ewma_var convention: out[i] uses r2[0..i]; init = mean of first
    21 squared returns. Returns daily sigma aligned to RETURN index i
    (return i ends on daily bar i+1)."""
    r = np.diff(np.log(daily_settle))
    r2 = r * r
    out = np.empty_like(r2)
    out[0] = max(r2[:EWMA_INIT_WIN].mean(), 1e-12)
    for i in range(1, r2.size):
        out[i] = EWMA_LAMBDA * out[i - 1] + (1.0 - EWMA_LAMBDA) * r2[i]
    return np.sqrt(out)


def freeze_plan(tons: int, spot: float) -> ProcurementPlan:
    """RED persistence latch -> engine-verbatim FREEZE plan (decision_agent
    RED branch: 25% bought 'NOW' (horizon 1), 75% uncovered; the uncovered
    tons are charged at the furthest realized horizon by
    _realized_cost_for_plan - the hardening uncovered-tons semantics)."""
    bought = int(tons * 0.25)
    uncovered = tons - bought
    cost = bought * spot
    return ProcurementPlan(
        total_tons=bought,
        windows=[PurchaseWindow(
            horizon=1, label="NOW", tons=bought,
            expected_price=spot, price_low=spot * 0.8, price_high=spot * 1.5,
            cost_expected=cost, cost_worst_case=cost * 1.5,
        )],
        total_cost_expected=cost,
        total_cost_worst_case=cost * 1.5,
        cost_if_all_now=tons * spot,
        expected_savings=0.0,
        worst_case_savings=0.0,
        strategy="FREEZE",
        reasoning="G5-B RED persistence latch: PSY flag@cv95 at origin with "
                  "trailing-21d return > 0 (upward explosive episode).",
        tons_required=tons,
        uncovered_tons=uncovered,
        deferred_liability_eur=uncovered * spot,
    )


# ---------------------------------------------------------------------------
# Shared window loop
# ---------------------------------------------------------------------------

def build_fundamental():
    """Mirror run_backtest's auto-build (shared across windows)."""
    from carbonedge.fundamental.balance_model import FundamentalModel
    from carbonedge.fundamental.cap_schedule import build_cap_schedule
    from carbonedge.fundamental.data_sources import load_ets_csv
    try:
        caps = build_cap_schedule()
        emissions = load_ets_csv()
        if emissions.verified_emissions:
            return FundamentalModel(cap_schedule=caps, emissions_data=emissions)
    except Exception as exc:  # noqa: BLE001 - mirror harness fallback
        print(f"[warn] fundamental model unavailable: {exc}")
    return None


def run_agent_window(forecast, spot, hist_prices, warm_prices, eval_date,
                     fundamental, plan_override=None):
    if plan_override is not None:
        return plan_override
    regime_monitor = _build_regime_monitor(warm_prices)
    driver = _seed_driver_monitor(
        {d: p for d, p in hist_prices}, [d for d, _ in hist_prices])
    mac = build_mac_curve(current_ets_price=spot)
    decision = run_decision_agent(
        ets_forecast=forecast,
        mac_curve=mac,
        budget=COMPANY_PROFILE["annual_reduction_budget_eur"],
        current_ets_price=spot,
        allowances_needed=TONS,
        regime_monitor=regime_monitor,
        historical_prices=[p for _, p in hist_prices],
        fundamental_model=fundamental,
        driver_monitor=driver,
        evaluation_date=eval_date,
    )
    return decision.procurement


def cvar95(costs_per_ton: np.ndarray) -> float:
    n = costs_per_ton.size
    tail_n = max(1, math.ceil(0.05 * n))
    return float(np.sort(costs_per_ton)[-tail_n:].mean())


def main():
    t_start = time.time()
    _psy.set_runtime_asymptotic(True)

    prices = json.loads(PRICES_FILE.read_text())
    sorted_dates = sorted(prices.keys())
    n = len(sorted_dates)
    assert n == 134

    eval_indices = list(range(WARMUP, n - HMAX, STEP))     # 60..126 -> 23
    print(f"[grid] {len(eval_indices)} windows: {sorted_dates[eval_indices[0]]} .. "
          f"{sorted_dates[eval_indices[-1]]} (warmup={WARMUP}, step={STEP}, h<={HMAX} realized)")

    dates_d, flag_d, prec_d, ret21_d = build_daily_signals()
    import pandas as pd
    ddf = pd.read_parquet(DRIVERS)
    daily_settle = np.asarray(ddf["eua_settle"], dtype=float)
    sig_d = ewma_sigma_series(daily_settle)   # sigma aligned to return index

    monthly = np.array([prices[d] for d in sorted_dates], dtype=float)
    fundamental = build_fundamental()

    # Per-window at-origin signal snapshot
    win_sig = []
    for ei in eval_indices:
        ed = sorted_dates[ei]
        td = daily_index_at_month_end(dates_d, ed)
        win_sig.append({
            "eval_date": ed,
            "daily_idx": td,
            "daily_date": str(dates_d[td].date()),
            "flag": bool(flag_d[td]),
            "p_rec": float(prec_d[td]),
            "ret21": float(ret21_d[td]),
            "latch": bool(flag_d[td] and ret21_d[td] > 0),
            "sigma_ewma_daily": float(sig_d[td - 1]),  # return ending on bar td
        })
        assert not np.isnan(prec_d[td]) and not np.isnan(ret21_d[td])

    n_latch = sum(w["latch"] for w in win_sig)
    n_flag = sum(w["flag"] for w in win_sig)
    print(f"[signals@windows] flags at origin: {n_flag}/23, RED latch (flag & up): "
          f"{n_latch}/23, p_rec range [{min(w['p_rec'] for w in win_sig):.3f}, "
          f"{max(w['p_rec'] for w in win_sig):.3f}]  <- power problem reported honestly")

    ARMS = ["base", "B", "C_ewma", "C_conf", "BC"]
    cost = {a: [] for a in ARMS}
    cost["buy_now"] = []
    strat = {a: [] for a in ARMS}
    detail = []

    for wi, ei in enumerate(eval_indices):
        ed = sorted_dates[ei]
        spot = float(prices[ed])
        hist_pairs = [(d, float(prices[d])) for d in sorted_dates[: ei + 1]]
        warm_prices = [float(prices[d]) for d in sorted_dates[max(0, ei - WARMUP): ei + 1]]
        past_only = [p for _, p in hist_pairs]
        realized_by_h = _realized_prices_by_horizon(sorted_dates, prices, ei, [1, 3, 6])
        assert set(realized_by_h) == {1, 3, 6}
        s = win_sig[wi]

        fc_base = make_random_walk_forecast(past_only, spot, [1, 3, 6])
        fc_B = widen_bands(fc_base, s["p_rec"])
        fc_ewma = forecast_ewma(past_only, spot, s["sigma_ewma_daily"])
        fc_conf = forecast_conformal(monthly, ei)
        fc_BC = widen_bands(fc_conf, s["p_rec"])

        override = freeze_plan(TONS, spot) if s["latch"] else None
        feeds = {"base": (fc_base, None), "B": (fc_B, override),
                 "C_ewma": (fc_ewma, None), "C_conf": (fc_conf, None),
                 "BC": (fc_BC, override)}

        row = {"eval_date": ed, "spot": spot, **{k: s[k] for k in ("flag", "p_rec", "ret21", "latch")}}
        cost["buy_now"].append(spot)  # per ton
        for arm in ARMS:
            fc, ov = feeds[arm]
            plan = run_agent_window(fc, spot, hist_pairs, warm_prices, ed,
                                    fundamental, plan_override=ov)
            c = _realized_cost_for_plan(plan, spot, realized_by_h) / TONS
            cost[arm].append(c)
            strat[arm].append(plan.strategy)
            row[f"{arm}_cost_t"] = round(c, 4)
            row[f"{arm}_strategy"] = plan.strategy
            row[f"{arm}_uncovered"] = int(getattr(plan, "uncovered_tons", 0) or 0)
        detail.append(row)
        print(f"[{wi+1:2d}/23] {ed} spot={spot:6.2f} latch={int(s['latch'])} "
              f"p_rec={s['p_rec']:.3f} | " +
              " ".join(f"{a}={cost[a][-1]:.2f}({strat[a][-1][:6]})" for a in ARMS))

    for k in cost:
        cost[k] = np.asarray(cost[k])

    # ---- BASELINES FIRST (iron rule 3) ----
    print("\n=== BASELINES (computed first) ===")
    bn = cost["buy_now"]
    print(f"buy_now : mean {bn.mean():.3f} EUR/t | CVaR95 {cvar95(bn):.3f}")
    b = cost["base"]
    print(f"base    : mean {b.mean():.3f} EUR/t | CVaR95 {cvar95(b):.3f} | "
          f"saving vs buy_now {np.mean(bn-b):+.3f} EUR/t | win {np.mean(b<bn)*100:.0f}%")

    # ---- Repro guard: hardening run_backtest must match the base arm ----
    print("\n=== REPRO GUARD (hardening run_backtest, naive, warmup=60, step=3) ===")
    bt = run_backtest(
        prices, forecast_mode="naive", warmup_months=WARMUP, step_months=STEP,
        min_windows=6, seed=SEED, use_asymptotic_psy=True, allowances_needed=TONS,
    )
    guard = {w.evaluation_date: w.realized_cost_agent / TONS for w in bt.windows}
    diffs = [abs(guard[d["eval_date"]] - cost["base"][i])
             for i, d in enumerate(detail) if d["eval_date"] in guard]
    assert len(diffs) == len(eval_indices), "window grids diverged"
    max_diff = max(diffs)
    print(f"guard windows matched: {len(diffs)}/23, max |cost/t diff| = {max_diff:.2e}")
    assert max_diff < 1e-6, "base arm does NOT reproduce the hardening harness"

    # ---- Metrics, gates, DM ----
    thresholds = (0.10, 0.20)
    cvar_bn = cvar95(bn)
    results = {}
    tests = {}

    def dm(a, bref):
        r = diebold_mariano(cost[a], cost[bref], horizon=DM_HORIZON, alternative="less")
        return {"mean_saving_eur_t": float(np.mean(cost[bref] - cost[a])),
                "p_one_sided": float(r.p_value), "dm_stat": float(r.statistic), "n": int(r.n)}

    for arm in ARMS:
        c = cost[arm]
        sav = bn - c
        res = {
            "mean_cost_t": float(c.mean()),
            "mean_saving_vs_buynow_eur_t": float(sav.mean()),
            "pooled_saving_pct": float(1.0 - c.sum() / bn.sum()),
            "win_rate_vs_buynow": float(np.mean(c < bn)),
            "cvar95_cost_t": cvar95(c),
            "cvar95_buynow_t": cvar_bn,
            "strategies": {x: strat[arm].count(x) for x in sorted(set(strat[arm]))},
            "G5a_mean_gt_0.10": bool(sav.mean() > thresholds[0]),
            "G5a_mean_gt_0.20": bool(sav.mean() > thresholds[1]),
            "G5b_cvar_ok": bool(cvar95(c) <= cvar_bn * 1.01),
            "G5c_winrate_ok": bool(np.mean(c < bn) >= 0.55),
        }
        results[arm] = res

    tests["G5base"] = dm("base", "buy_now")
    tests["G5Ba"] = dm("B", "buy_now")
    tests["G5Bb"] = dm("B", "base")
    tests["G5Ca"] = dm("C_ewma", "buy_now")
    tests["G5Cb"] = dm("C_ewma", "base")
    tests["G5Cc"] = dm("C_conf", "buy_now")
    tests["G5Cd"] = dm("C_conf", "base")
    tests["G5BCa"] = dm("BC", "buy_now")
    tests["G5BCb"] = dm("BC", "base")

    print("\n=== ARMS vs buy-now-100% (G5 gates) ===")
    for arm in ARMS:
        r = results[arm]
        print(f"{arm:7s}: mean {r['mean_cost_t']:.3f} | save {r['mean_saving_vs_buynow_eur_t']:+.3f} EUR/t "
              f"({r['pooled_saving_pct']*100:+.2f}%) | win {r['win_rate_vs_buynow']*100:.0f}% | "
              f"CVaR95 {r['cvar95_cost_t']:.3f} (bn {cvar_bn:.3f}) | "
              f"G5a>{thresholds[0]}:{r['G5a_mean_gt_0.10']} G5b:{r['G5b_cvar_ok']} G5c:{r['G5c_winrate_ok']}")
    print("\n=== registered DM rows (one-sided 'less', horizon=2, HLN) ===")
    for k, v in tests.items():
        print(f"{k:7s}: mean_saving {v['mean_saving_eur_t']:+8.3f} EUR/t  p={v['p_one_sided']:.4f}  (n={v['n']})")

    out = {
        "meta": {
            "registered_id": "G5/exp009",
            "framing": "ENGINEERING QA / composition round - not booked alpha",
            "engine": "hardening worktree @5d87b56 (uncovered-tons charge)",
            "windows": len(eval_indices),
            "grid": {"warmup": WARMUP, "step": STEP, "hmax": HMAX,
                     "first": sorted_dates[eval_indices[0]], "last": sorted_dates[eval_indices[-1]]},
            "tons": TONS, "n_paths": N_PATHS, "seed": SEED,
            "pythonhashseed": os.environ.get("PYTHONHASHSEED"),
            "cv95": CV95_REGISTERED, "tail": TAIL, "h_days": H_DAYS,
            "dm_horizon_fold_units": DM_HORIZON,
            "latched_windows": n_latch, "flagged_windows": n_flag,
            "repro_guard_max_diff": max_diff,
            "no_holdout_note": "no untouched 12-month holdout remains (series ends 2026-05); one-shot holdout clause of G5 NOT satisfiable - flagged",
            "wall_seconds": round(time.time() - t_start, 1),
        },
        "window_signals": win_sig,
        "per_window": detail,
        "results": results,
        "tests": tests,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2))
    print(f"\n[done] wall {time.time()-t_start:.0f}s -> {OUT_JSON}")


if __name__ == "__main__":
    main()
