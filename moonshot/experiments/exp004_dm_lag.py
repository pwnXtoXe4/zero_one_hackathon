"""Exp #4 addendum — DM truncation-lag power diagnostic (DESCRIPTIVE ONLY).

The pre-registered DM (exp004_vol.py) used the eval.py module-default
Newey-West truncation lag = h-1, where h is the horizon in TRADING DAYS but
the loss series is indexed by FOLD (folds sampled every step=5 days). The
h-step-ahead target overlap in fold units is ceil(h/step)-1:
    h=1  -> 0 folds   (registered lag 0  — tight already)
    h=5  -> 0 folds   (registered lag 4  folds = 20 days — over-conservative)
    h=21 -> 4 folds   (registered lag 20 folds = 100 days — over-conservative)
This script recomputes every model-vs-baseline one-sided DM p at the tight
lag. NOT pre-registered => NOT new BH-family rows; the registered p-values
stand for all gates. Purpose: size the power cost for iteration-3 planning
(e.g. whether step=1 folds could make the h=21 vs-EWMA edge testable).

Replication guard: p at the registered lag must match exp004_results.json
to 1e-9 (all forecasts deterministic incl. EGARCH sim seed), else abort.

Run: python -m moonshot.experiments.exp004_dm_lag
"""
from __future__ import annotations

import json
import math
import warnings
from pathlib import Path

import numpy as np

from moonshot.eval import daily_splits, diebold_mariano, qlike
from moonshot.experiments.exp004_vol import (
    BASELINES,
    HORIZONS,
    MODELS,
    EWMA_LAMBDA,
    ROLL_WIN,
    HAR_W,
    HAR_M,
    OUT_JSON as MAIN_JSON,
    ewma_var,
    fit_garch_paths,
    forward_mean,
    har_forecast,
    load_returns,
    rolling_mean,
)

warnings.filterwarnings("ignore")

STEP = 5
OUT = Path(__file__).resolve().parent / "exp004_dm_lag.json"


def main():
    landed = json.loads(MAIN_JSON.read_text())
    r, dates = load_returns()
    N = r.size
    r2 = r ** 2
    rv_w = rolling_mean(r2, HAR_W)
    rv_m = rolling_mean(r2, HAR_M)
    ewma = ewma_var(r2, EWMA_LAMBDA)
    roll21 = rolling_mean(r2, ROLL_WIN)
    fwd = {h: forward_mean(r2, h) for h in HORIZONS}
    folds = {h: daily_splits(N, h) for h in HORIZONS}

    union_origins = sorted({f.origin for h in HORIZONS for f in folds[h]})
    paths, _, _ = fit_garch_paths(r * 100.0, union_origins)

    out = {"note": "descriptive power diagnostic; registered p-values stand",
           "per_horizon": {}}
    for h in HORIZONS:
        origins = np.array([f.origin for f in folds[h]])
        tgt = fwd[h][origins]
        m_ = tgt > 0
        fcs = {
            "har": np.array([har_forecast(r2, rv_w, rv_m, fwd[h], f.origin,
                                          h)[0] for f in folds[h]]),
            "ewma094": ewma[origins],
            "roll21": roll21[origins],
        }
        for m in ("garch11", "egarch", "gjr"):
            fcs[m] = np.array([paths[m][f.origin][:h].mean()
                               for f in folds[h]])
        loss = {k: qlike(tgt[m_], v[m_], pointwise=True)
                for k, v in fcs.items()}

        tight = max(math.ceil(h / STEP) - 1, 0)
        entry = {"tight_lag_folds": tight, "registered_lag_folds": h - 1,
                 "pairs": {}}
        for mod in MODELS:
            for b in BASELINES:
                dm_reg = diebold_mariano(loss[mod], loss[b], horizon=h,
                                         alternative="less")
                p_landed = landed["per_horizon"][str(h)]["pairs"][
                    f"{mod}_vs_{b}"]["p_one_sided"]
                if abs(dm_reg.p_value - p_landed) > 1e-9:
                    raise AssertionError(
                        f"replication guard failed {mod}_vs_{b} h={h}: "
                        f"{dm_reg.p_value} != landed {p_landed}")
                dm_t = diebold_mariano(loss[mod], loss[b], horizon=h,
                                       alternative="less", max_lag=tight)
                entry["pairs"][f"{mod}_vs_{b}"] = {
                    "p_registered_lag": float(dm_reg.p_value),
                    "p_tight_lag": float(dm_t.p_value),
                }
        out["per_horizon"][str(h)] = entry
        print(f"-- h={h} (tight lag {tight} vs registered {h-1}) --")
        for pair, d in entry["pairs"].items():
            print(f"  {pair:22s} p_reg={d['p_registered_lag']:.4g}  "
                  f"p_tight={d['p_tight_lag']:.4g}")

    OUT.write_text(json.dumps(out, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
