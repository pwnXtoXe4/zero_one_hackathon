"""
CarbonEdge -- Robust statistical validation of the naive (honest) timing policy.

Turns the shaky n=29 monthly result into a high-confidence yes/no on whether the
naive procurement policy beats (a) buy-all-at-spot and (b) uniform DCA (equal_thirds).

Runs:
  1. DAILY overlapping backtest (step=21 trading days, warmup=504, ~100 windows)
  2. DAILY non-overlapping backtest (step=126 -- independent 6mo windows)
  3. MULTI-SEED monthly robustness (12 seeds)
  4. BLOCK (stationary) bootstrap 95% CI on per-window % savings (daily series)
  5. DAILY oracle ceiling -> engine blocks daily oracle (needs c=1.0), so the
     oracle ceiling is reported on the MONTHLY series instead.

Runner-side speed knobs (NO engine source edits, same pattern as
scripts/run_savings_backtest.py's _fast_opt):
  * _fast_opt: inject smaller Monte-Carlo path count into the CVaR optimizer.
  * _bounded_psy: bound the price history handed to PSY's O(T^2) BSADF. At daily
    resolution the full ~2700-pt history makes PSY ~3.6M ADF fits/window (stall).
    PSY is a ROLLING explosiveness test; the trailing PSY_TAIL (~24 trading-mo)
    obs is statistically standard and keeps each window tractable. Monthly runs
    (T~130) are unaffected (tail > T).
"""

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

# ---- Speed knob 1: optimizer Monte-Carlo paths -----------------------------
import carbonedge.decision_agent as _da  # noqa: E402
from carbonedge.procurement.optimizer import optimize_procurement as _opt  # noqa: E402

N_PATHS = 3000


def _fast_opt(*a, **k):
    k.setdefault("n_paths", N_PATHS)
    return _opt(*a, **k)


_da.optimize_procurement = _fast_opt

# ---- Speed knob 2: bound PSY history (daily only) --------------------------
import carbonedge.enhancement.regime_enhancer as _re  # noqa: E402
from carbonedge.enhancement.psy_bubble import psy_test as _psy_test  # noqa: E402

PSY_TAIL = 504  # ~24 trading-months; statistically standard PSY window


def _bounded_psy(prices, *a, **k):
    if len(prices) > PSY_TAIL:
        prices = prices[-PSY_TAIL:]
    return _psy_test(prices, *a, **k)


_re.psy_test = _bounded_psy

from carbonedge.backtest import run_backtest  # noqa: E402

DAILY_CSV = REPO / "data" / "raw" / "carbon_emission_futures_data.csv"
MONTHLY_JSON = REPO / "eu_ets_monthly_prices.json"
OUT = REPO / "data" / "prepared" / "robust_validation.json"
STAGE_DIR = REPO / "data" / "prepared"
TONS = 1_000_000


def _stage_path(stage):
    return STAGE_DIR / f"robust_{stage}.json"


# ---------------------------------------------------------------------------
def load_daily_prices():
    rows = {}
    with open(DAILY_CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                p = float(r["Price"].replace(",", ""))
            except (ValueError, KeyError):
                continue
            dt = datetime.strptime(r["Date"].strip(), "%m/%d/%Y")
            rows[dt.strftime("%Y-%m-%d")] = p
    return dict(sorted(rows.items()))


def per_window_pct(windows, attr_base):
    """Per-window % savings = (base - agent)/base; pooled = 1 - sum(agent)/sum(base)."""
    pairs = [(w.realized_cost_agent, getattr(w, attr_base)) for w in windows
             if getattr(w, attr_base) is not None]
    if not pairs:
        return None
    ta = sum(a for a, _ in pairs)
    tb = sum(b for _, b in pairs)
    pooled = (tb - ta) / tb if tb else 0.0
    series = [(b - a) / b for a, b in pairs if b]
    return {"n": len(pairs), "pooled_pct": pooled,
            "mean_window_pct": float(np.mean(series)) if series else 0.0,
            "series": series}


def dm_block(stats):
    if stats is None:
        return None
    return {"mean_savings_eur": stats.mean_savings,
            "dm_statistic": stats.dm_statistic,
            "dm_p_value": stats.dm_p_value,
            "dm_significant": bool(stats.dm_significant)}


def summarize(bt):
    spot = per_window_pct(bt.windows, "realized_cost_spot")
    dca = per_window_pct(bt.windows, "realized_cost_equal_thirds")
    return {
        "n_windows": bt.total_windows,
        "win_rate_vs_spot": bt.win_rate,
        "vs_spot": {"pooled_pct": spot["pooled_pct"], "mean_window_pct": spot["mean_window_pct"],
                    "n": spot["n"], "dm": dm_block(bt.stats_vs_spot)},
        "vs_dca": {"pooled_pct": dca["pooled_pct"], "mean_window_pct": dca["mean_window_pct"],
                   "n": dca["n"], "dm": dm_block(bt.stats_vs_equal_thirds)},
        "strategy_counts": bt.strategy_counts,
        "_spot_series": spot["series"],
        "_dca_series": dca["series"],
    }


def stationary_bootstrap_ci(series, block_len=126, n_boot=5000, seed=42, alpha=0.05):
    """Politis-Romano stationary bootstrap 95% CI on the MEAN of `series`.

    Geometric block length with expected size `block_len` to respect the
    overlap-induced autocorrelation (block >= horizon in ticks).
    """
    x = np.asarray(series, dtype=float)
    n = len(x)
    if n < 2:
        return {"mean": float(np.mean(x)) if n else 0.0, "ci_low": float("nan"),
                "ci_high": float("nan"), "n": n}
    rng = np.random.default_rng(seed)
    p = 1.0 / float(block_len)
    means = np.empty(n_boot)
    for b in range(n_boot):
        idx = np.empty(n, dtype=int)
        i = rng.integers(0, n)
        for t in range(n):
            idx[t] = i
            if rng.random() < p:
                i = rng.integers(0, n)
            else:
                i = (i + 1) % n
        means[b] = x[idx].mean()
    lo = float(np.percentile(means, 100 * alpha / 2))
    hi = float(np.percentile(means, 100 * (1 - alpha / 2)))
    return {"mean": float(x.mean()), "ci_low": lo, "ci_high": hi,
            "n": n, "block_len": block_len, "n_boot": n_boot,
            "includes_zero": bool(lo <= 0.0 <= hi)}


# ---------------------------------------------------------------------------
def run_daily(prices, step_ticks, label):
    n = len(prices)
    t0 = time.time()
    bt = run_backtest(prices, forecast_mode="naive", cadence_ticks_per_month=21,
                      warmup_ticks=504, step_ticks=step_ticks, min_windows=10,
                      use_asymptotic_psy=True, seed=42, allowances_needed=TONS)
    elapsed = time.time() - t0
    s = summarize(bt)
    s["elapsed_s"] = round(elapsed, 1)
    s["step_ticks"] = step_ticks
    s["psy_tail"] = PSY_TAIL
    s["n_paths"] = N_PATHS
    print(f"[{label}] n={s['n_windows']} elapsed={elapsed:.0f}s "
          f"win={s['win_rate_vs_spot']:.2f} "
          f"spot_pooled={s['vs_spot']['pooled_pct']*100:+.2f}% (dm_p={s['vs_spot']['dm']['dm_p_value']:.4f}) "
          f"dca_pooled={s['vs_dca']['pooled_pct']*100:+.2f}% (dm_p={s['vs_dca']['dm']['dm_p_value']:.4f})",
          flush=True)
    return s


def run_multiseed_monthly(seeds):
    prices = json.loads(MONTHLY_JSON.read_text())
    rows = []
    for sd in seeds:
        bt = run_backtest(prices, forecast_mode="naive", warmup_months=48, step_months=3,
                          min_windows=6, use_asymptotic_psy=True, seed=sd,
                          allowances_needed=TONS)
        spot = per_window_pct(bt.windows, "realized_cost_spot")
        dca = per_window_pct(bt.windows, "realized_cost_equal_thirds")
        rows.append({"seed": sd, "n": bt.total_windows,
                     "spot_pooled_pct": spot["pooled_pct"],
                     "dca_pooled_pct": dca["pooled_pct"],
                     "spot_dm_p": bt.stats_vs_spot.dm_p_value if bt.stats_vs_spot else None,
                     "dca_dm_p": bt.stats_vs_equal_thirds.dm_p_value if bt.stats_vs_equal_thirds else None})
        print(f"[monthly seed={sd}] n={bt.total_windows} "
              f"spot={spot['pooled_pct']*100:+.2f}% dca={dca['pooled_pct']*100:+.2f}%", flush=True)
    spot_arr = np.array([r["spot_pooled_pct"] for r in rows])
    dca_arr = np.array([r["dca_pooled_pct"] for r in rows])
    return {"seeds": rows,
            "spot_pooled_mean": float(spot_arr.mean()), "spot_pooled_std": float(spot_arr.std(ddof=1)),
            "dca_pooled_mean": float(dca_arr.mean()), "dca_pooled_std": float(dca_arr.std(ddof=1))}


def run_oracle_monthly():
    prices = json.loads(MONTHLY_JSON.read_text())
    bt = run_backtest(prices, forecast_mode="oracle", warmup_months=48, step_months=3,
                      min_windows=6, use_asymptotic_psy=True, seed=42, allowances_needed=TONS)
    spot = per_window_pct(bt.windows, "realized_cost_spot")
    dca = per_window_pct(bt.windows, "realized_cost_equal_thirds")
    return {"n_windows": bt.total_windows,
            "vs_spot_pooled_pct": spot["pooled_pct"], "vs_dca_pooled_pct": dca["pooled_pct"],
            "win_rate_vs_spot": bt.win_rate}


def _add_bootstrap(stage_result, blk):
    if "_spot_series" in stage_result:
        stage_result["bootstrap_vs_spot"] = stationary_bootstrap_ci(stage_result["_spot_series"], block_len=blk)
        stage_result["bootstrap_vs_dca"] = stationary_bootstrap_ci(stage_result["_dca_series"], block_len=blk)
    return stage_result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all",
                    help="daily_overlap | daily_nonoverlap | multiseed | oracle | merge | all")
    args = ap.parse_args()
    STAGE_DIR.mkdir(parents=True, exist_ok=True)

    # Each stage writes its OWN file to avoid races when run concurrently.
    if args.stage == "daily_overlap":
        prices = load_daily_prices()
        res = _add_bootstrap(run_daily(prices, step_ticks=21, label="daily_overlap"), blk=126)
        _stage_path("daily_overlap").write_text(json.dumps(res, indent=2))
    elif args.stage == "daily_nonoverlap":
        prices = load_daily_prices()
        res = _add_bootstrap(run_daily(prices, step_ticks=126, label="daily_nonoverlap"), blk=1)
        _stage_path("daily_nonoverlap").write_text(json.dumps(res, indent=2))
    elif args.stage == "multiseed":
        res = run_multiseed_monthly(list(range(42, 54)))
        _stage_path("multiseed").write_text(json.dumps(res, indent=2))
    elif args.stage == "oracle":
        res = run_oracle_monthly()
        _stage_path("oracle").write_text(json.dumps(res, indent=2))
    elif args.stage == "merge":
        merged = {}
        mapping = {"daily_overlap": "daily_overlapping",
                   "daily_nonoverlap": "daily_nonoverlapping",
                   "multiseed": "multiseed_monthly",
                   "oracle": "oracle_monthly_ceiling"}
        for stage, key in mapping.items():
            p = _stage_path(stage)
            if p.exists():
                d = json.loads(p.read_text())
                d.pop("_spot_series", None)
                d.pop("_dca_series", None)
                merged[key] = d
        OUT.write_text(json.dumps(merged, indent=2))
        print(f"\nMerged -> {OUT}")
    else:
        raise SystemExit(f"unknown stage {args.stage!r}")





if __name__ == "__main__":
    main()
