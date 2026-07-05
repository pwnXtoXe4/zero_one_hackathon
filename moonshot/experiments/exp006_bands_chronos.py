"""Exp #6 — bands-chronos (task E3, RESEARCH_INPUTS.md #E3).

Chronos-2 zero-shot + split-conformal RW bands vs the Exp #5 classical floor.
Pre-registered in experiments.jsonl (id E3/exp006) BEFORE this run.

Variants:
  (a) chronos2_zs   — amazon/chronos-2 zero-shot univariate on daily EUA settle
                      levels, 19 quantiles p05..p95 (rows sorted; crossings
                      counted). chronos-forecasting 2.3.1, CPU.
  (b) chronos2_cov  — same model with PAST-ONLY covariates (ttf_gas_close,
                      coal_api2_close, brent_close, power_de) on the contiguous
                      subsample where all 4 are non-NaN. No future covariate
                      values are passed => leakage-free by construction.
                      Control: chronos2_zs_sub (zero-shot on identical folds).
  (c) conformal_rw  — split-conformal RW bands: log-space h-step residuals
                      e_i = log y[i+h] - log y[i] for i + h <= origin (train
                      residuals only), two-sided (n+1)-adjusted order
                      statistics, band = y_origin * exp(Q_tau(e)).

Splits/metrics/DM: identical to Exp #5 — everything imported from
exp005_classical_floor (origin_h_map -> moonshot/eval.py daily_splits,
score_row, dm_report, TAUS). Comparators come from the landed exp005 artifact
files, aligned on common origins.

G1: context-ends-at-origin assert; NaN checks; shuffled-covariate control
(every 10th subsample origin, seed 42) — cov skill must vanish.
EPISTEMIC CAVEAT (not testable): Chronos-2 pretraining (release 2025-11)
may include EUA-correlated series covering most OOS folds => PASS = upper
bound on live skill; FAIL is conclusive (same frame as the Sybilion battery).

Subcommands: daily | dailyx | report
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from moonshot.eval import band_coverage  # noqa: E402  (coverage gate helper)
from moonshot.experiments.exp005_classical_floor import (  # noqa: E402
    DAILY_HS,
    DAILY_STEP,
    OUT_DIR,
    TAUS,
    dm_report,
    load_daily,
    new_store,
    origin_h_map,
    rw_drift_qrow,
    score_row,
    store_add,
)

DAILY_PARQUET = ROOT / "data" / "moonshot" / "daily_drivers.parquet"
COV_COLS = ["ttf_gas_close", "coal_api2_close", "brent_close", "power_de"]
BATCH = 32
MODEL_ID = "amazon/chronos-2"

warnings.filterwarnings("ignore")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------


def load_cov_subsample() -> tuple[np.ndarray, dict[str, np.ndarray], dict]:
    """Contiguous window where all 4 RAW covariates are non-NaN.

    Past-only covariates need no lag: EOD closes at t are known when the EUA
    settle at t (also EOD) is known. Future covariate values are never passed.
    """
    df = pd.read_parquet(DAILY_PARQUET)
    first = max(int(df.index.get_loc(df[c].first_valid_index())) for c in COV_COLS)
    last = min(int(df.index.get_loc(df[c].last_valid_index())) for c in COV_COLS)
    y = df["eua_settle"].to_numpy(dtype=float)[first : last + 1]
    covs = {c: df[c].to_numpy(dtype=float)[first : last + 1] for c in COV_COLS}
    assert not np.any(np.isnan(y))
    for c, v in covs.items():
        assert not np.any(np.isnan(v)), f"NaN in covariate {c}"
    meta = {
        "start": str(df.index[first].date()),
        "end": str(df.index[last].date()),
        "n": int(y.size),
        "covariates": COV_COLS,
        "lag": 0,
        "lag_note": "past-only covariates, EOD closes known at origin EOD; no future values passed",
    }
    return y, covs, meta


# ---------------------------------------------------------------------------
# forecasters
# ---------------------------------------------------------------------------

_PIPE = None


def pipe():
    global _PIPE
    if _PIPE is None:
        from chronos import BaseChronosPipeline

        t0 = time.time()
        _PIPE = BaseChronosPipeline.from_pretrained(MODEL_ID, device_map="cpu")
        print(f"loaded {MODEL_ID} ({type(_PIPE).__name__}) in {time.time()-t0:.1f}s", flush=True)
    return _PIPE


def chronos_batch(inputs: list, h_max: int) -> tuple[np.ndarray, int]:
    """Predict 19 quantiles for a batch. Returns (B, h_max, 19) sorted + #crossing rows."""
    q, _ = pipe().predict_quantiles(inputs, prediction_length=h_max, quantile_levels=TAUS)
    arr = np.stack([t.numpy()[0] for t in q])  # (B, h_max, 19); n_variates=1
    if np.any(np.isnan(arr)):
        raise ValueError("NaN in chronos quantiles")
    crossings = int(np.sum(np.any(np.diff(arr, axis=-1) < 0, axis=-1)))
    return np.sort(arr, axis=-1), crossings


def conformal_rw_qrow(y: np.ndarray, origin: int, h: int) -> np.ndarray:
    """Split-conformal RW band calibrated on train residuals only.

    e_i = log y[i+h] - log y[i] for all i with i + h <= origin (every residual
    resolves at or before the origin -> known at decision time). Two-sided
    (n+1)-adjusted order statistics: k = floor((n+1)*tau) for tau < 0.5,
    ceil((n+1)*tau) for tau >= 0.5, clipped to [1, n].
    """
    ly = np.log(y[: origin + 1])
    e = ly[h:] - ly[:-h]
    n = e.size
    es = np.sort(e)
    row = np.empty(len(TAUS))
    for j, tau in enumerate(TAUS):
        k = math.floor((n + 1) * tau) if tau < 0.5 else math.ceil((n + 1) * tau)
        k = min(max(k, 1), n)
        row[j] = es[k - 1]
    return float(y[origin]) * np.exp(row)


# ---------------------------------------------------------------------------
# legs
# ---------------------------------------------------------------------------


def run_daily(out_path: Path) -> None:
    """Full-series leg: chronos2_zs + conformal_rw on exp005 daily folds."""
    y = load_daily()
    omap = origin_h_map(y.size, "daily")
    origins = sorted(omap.keys())
    models = ["chronos2_zs", "conformal_rw", "chronos2_zs_ctx512"]
    store = new_store(models, DAILY_HS)
    from moonshot.experiments.exp005_classical_floor import mase_scale  # local import

    t0 = time.time()
    total_cross = 0
    # --- conformal_rw (cheap, sequential) ---
    for origin in origins:
        scale = mase_scale(y[: origin + 1], 1)
        for h in omap[origin]:
            qrow = conformal_rw_qrow(y, origin, h)
            store_add(store, "conformal_rw", h, origin, score_row(qrow, float(y[origin + h]), scale))
    print(f"[daily] conformal_rw done ({time.time()-t0:.0f}s)", flush=True)

    # --- chronos2_zs (batched) ---
    for b0 in range(0, len(origins), BATCH):
        chunk = origins[b0 : b0 + BATCH]
        inputs = []
        for origin in chunk:
            ctx = y[: origin + 1]
            assert ctx[-1] == y[origin], "context must end at origin"  # G1
            inputs.append(ctx)
        arr, cross = chronos_batch(inputs, max(DAILY_HS))
        total_cross += cross
        for i, origin in enumerate(chunk):
            scale = mase_scale(y[: origin + 1], 1)
            for h in omap[origin]:
                store_add(
                    store, "chronos2_zs", h, origin,
                    score_row(arr[i, h - 1], float(y[origin + h]), scale),
                )
        done = min(b0 + BATCH, len(origins))
        print(f"[daily] chronos2_zs {done}/{len(origins)} origins ({time.time()-t0:.0f}s)", flush=True)

    # --- sensitivity: context_length=512 on every 10th origin (not a BH row) ---
    sub = origins[::10]
    for b0 in range(0, len(sub), BATCH):
        chunk = sub[b0 : b0 + BATCH]
        inputs = [y[max(0, o - 511) : o + 1] for o in chunk]
        arr, _ = chronos_batch(inputs, max(DAILY_HS))
        for i, origin in enumerate(chunk):
            scale = mase_scale(y[: origin + 1], 1)
            for h in omap[origin]:
                store_add(
                    store, "chronos2_zs_ctx512", h, origin,
                    score_row(arr[i, h - 1], float(y[origin + h]), scale),
                )
    payload = {
        "meta": {
            "leg": "daily",
            "model_id": MODEL_ID,
            "n_origins": len(origins),
            "quantile_crossing_rows_sorted": total_cross,
            "wall_s": round(time.time() - t0, 1),
        },
        "records": store,
    }
    out_path.write_text(json.dumps(payload))
    for m in models:
        for h in DAILY_HS:
            s = store[m][str(h)]
            if s["crps"]:
                print(
                    f"[daily] {m:20s} h={h:2d} n={len(s['crps']):4d} "
                    f"CRPS={np.mean(s['crps']):.4f} MASE={np.mean(s['scaled_err']):.4f} "
                    f"cov80={np.mean(s['in80']):.3f} cov90={np.mean(s['in90']):.3f}"
                )
    print(f"[daily] crossing rows (pre-sort): {total_cross}; written -> {out_path}", flush=True)


def run_dailyx(out_path: Path) -> None:
    """Covariate leg on the all-covariates subsample: baseline FIRST, then
    chronos2_zs_sub, chronos2_cov, shuffled-covariate G1 control."""
    y, covs, meta = load_cov_subsample()
    omap = origin_h_map(y.size, "daily")
    origins = sorted(omap.keys())
    models = ["rw_drift_log_sub", "chronos2_zs_sub", "chronos2_cov", "chronos2_cov_shuffled"]
    store = new_store(models, DAILY_HS)
    from moonshot.experiments.exp005_classical_floor import mase_scale

    t0 = time.time()
    # --- baseline FIRST on identical folds (iron rule 3) ---
    for origin in origins:
        scale = mase_scale(y[: origin + 1], 1)
        for h in omap[origin]:
            qrow = rw_drift_qrow(y[: origin + 1], h, True)
            store_add(store, "rw_drift_log_sub", h, origin, score_row(qrow, float(y[origin + h]), scale))
    print(f"[dailyx] baseline done ({time.time()-t0:.0f}s) n_origins={len(origins)} window={meta['start']}..{meta['end']}", flush=True)

    def run_variant(name: str, with_cov: bool, origin_list, cov_perm=None):
        for b0 in range(0, len(origin_list), BATCH):
            chunk = origin_list[b0 : b0 + BATCH]
            inputs = []
            for origin in chunk:
                ctx = y[: origin + 1]
                assert ctx[-1] == y[origin]  # G1
                if with_cov:
                    src = cov_perm if cov_perm is not None else covs
                    inputs.append(
                        {"target": ctx, "past_covariates": {c: src[c][: origin + 1] for c in COV_COLS}}
                    )
                else:
                    inputs.append(ctx)
            arr, _ = chronos_batch(inputs, max(DAILY_HS))
            for i, origin in enumerate(chunk):
                scale = mase_scale(y[: origin + 1], 1)
                for h in omap[origin]:
                    store_add(store, name, h, origin, score_row(arr[i, h - 1], float(y[origin + h]), scale))
            print(f"[dailyx] {name} {min(b0+BATCH,len(origin_list))}/{len(origin_list)} ({time.time()-t0:.0f}s)", flush=True)

    run_variant("chronos2_zs_sub", False, origins)
    run_variant("chronos2_cov", True, origins)
    # --- G1 shuffled-covariate control: every 10th origin, covariate rows
    # time-permuted with seed 42 (same permutation all origins) ---
    rng = np.random.default_rng(42)
    perm = rng.permutation(y.size)
    cov_perm = {c: v[perm] for c, v in covs.items()}
    run_variant("chronos2_cov_shuffled", True, origins[::10], cov_perm=cov_perm)

    payload = {
        "meta": {
            "leg": "dailyx",
            "model_id": MODEL_ID,
            "n_origins": len(origins),
            "x_meta": meta,
            "wall_s": round(time.time() - t0, 1),
        },
        "records": store,
    }
    out_path.write_text(json.dumps(payload))
    for m in models:
        for h in DAILY_HS:
            s = store[m][str(h)]
            if s["crps"]:
                print(
                    f"[dailyx] {m:22s} h={h:2d} n={len(s['crps']):4d} "
                    f"CRPS={np.mean(s['crps']):.4f} cov80={np.mean(s['in80']):.3f} "
                    f"cov90={np.mean(s['in90']):.3f}"
                )
    print(f"written -> {out_path}", flush=True)


# ---------------------------------------------------------------------------
# report: DM vs exp005 comparators + coverage gate + BH rows E3a..E3l
# ---------------------------------------------------------------------------

COVERAGE_GATE = {"cov80": (0.72, 0.88), "cov90": (0.85, 0.95)}


def _slot_summary(slot: dict) -> dict:
    return {
        "n": len(slot["crps"]),
        "crps": float(np.mean(slot["crps"])),
        "mase": float(np.mean(slot["scaled_err"])),
        "pin10": float(np.mean(slot["pin10"])),
        "pin50": float(np.mean(slot["pin50"])),
        "pin90": float(np.mean(slot["pin90"])),
        "cov80": float(np.mean(slot["in80"])),
        "cov90": float(np.mean(slot["in90"])),
        "cov80_in_gate": bool(0.72 <= np.mean(slot["in80"]) <= 0.88),
        "cov90_in_gate": bool(0.85 <= np.mean(slot["in90"]) <= 0.95),
    }


def run_report() -> None:
    daily = json.loads((OUT_DIR / "exp006_results_daily.json").read_text())["records"]
    dailyx = json.loads((OUT_DIR / "exp006_results_dailyx.json").read_text())
    bl5 = json.loads((OUT_DIR / "exp005_baselines_daily.json").read_text())["records"]
    md5 = json.loads((OUT_DIR / "exp005_results_daily.json").read_text())["records"]
    floor = json.loads((OUT_DIR / "exp005_summary.json").read_text())["floor"]["daily"]

    out: dict = {"models": {}, "bh_rows": {}, "floor_daily": floor}
    for m in ["chronos2_zs", "conformal_rw", "chronos2_zs_ctx512"]:
        out["models"][m] = {str(h): _slot_summary(daily[m][str(h)]) for h in DAILY_HS if daily[m][str(h)]["crps"]}
    for m in ["rw_drift_log_sub", "chronos2_zs_sub", "chronos2_cov", "chronos2_cov_shuffled"]:
        out["models"][m] = {
            str(h): _slot_summary(dailyx["records"][m][str(h)])
            for h in DAILY_HS
            if dailyx["records"][m][str(h)]["crps"]
        }

    # BH rows (pre-registered E3a..E3l)
    rows = [
        ("E3a", "chronos2_zs", daily, "rw_drift_log", bl5, 1),
        ("E3b", "chronos2_zs", daily, "rw_drift_log", bl5, 5),
        ("E3c", "chronos2_zs", daily, "rw_drift_log", bl5, 21),
        ("E3d", "chronos2_zs", daily, "auto_ets", md5, 1),
        ("E3e", "chronos2_zs", daily, "auto_ets", md5, 5),
        ("E3f", "chronos2_zs", daily, "auto_ets", md5, 21),
        ("E3g", "conformal_rw", daily, "rw_drift_log", bl5, 1),
        ("E3h", "conformal_rw", daily, "rw_drift_log", bl5, 5),
        ("E3i", "conformal_rw", daily, "rw_drift_log", bl5, 21),
        ("E3j", "chronos2_cov", dailyx["records"], "chronos2_zs_sub", dailyx["records"], 1),
        ("E3k", "chronos2_cov", dailyx["records"], "chronos2_zs_sub", dailyx["records"], 5),
        ("E3l", "chronos2_cov", dailyx["records"], "chronos2_zs_sub", dailyx["records"], 21),
    ]
    for rid, m, mstore, base, bstore, h in rows:
        rep = dm_report(mstore[m][str(h)], bstore[base][str(h)], h, DAILY_STEP)
        rep.update({"model": m, "baseline": base, "h": h})
        out["bh_rows"][rid] = rep
        print(
            f"{rid}: {m} vs {base} h={h:2d} n={rep['n']} "
            f"CRPS {rep['crps_model']:.4f} vs {rep['crps_base']:.4f} "
            f"ratio={rep['ratio']:.4f} p={rep['p_one_sided']:.4g}"
        )

    # unlock rule: beat the exp005 floor HOLDER per h at p<0.05
    unlock: dict = {}
    for h in DAILY_HS:
        holder = floor[str(h)]["floor_holder"]
        rid = {1: "E3a", 5: "E3e", 21: "E3f"}[h]  # holder: h1 rw_drift_log, h5/21 auto_ets
        r = out["bh_rows"][rid]
        # also allow the cov variant vs floor holder — computed as consequence
        unlock[str(h)] = {
            "floor_holder": holder,
            "row_used": rid,
            "ratio": r["ratio"],
            "p": r["p_one_sided"],
            "beats_floor_p05": bool(r["ratio"] < 1.0 and r["p_one_sided"] < 0.05),
        }
    out["unlock_e5"] = {
        "per_h": unlock,
        "unlocked": any(v["beats_floor_p05"] for v in unlock.values()),
    }

    # G1 shuffled-covariate control: cov-vs-zs skill on the shuffled folds
    ctl = {}
    for h in DAILY_HS:
        sl = dailyx["records"]["chronos2_cov_shuffled"][str(h)]
        zl = dailyx["records"]["chronos2_zs_sub"][str(h)]
        if sl["crps"]:
            from moonshot.experiments.exp005_classical_floor import _aligned

            la, lb = _aligned(sl, zl)
            ctl[str(h)] = {
                "n": int(la.size),
                "crps_shuffled_cov": float(la.mean()),
                "crps_zs_same_folds": float(lb.mean()),
                "ratio": float(la.mean() / lb.mean()),
            }
    out["g1_shuffled_cov"] = ctl

    path = OUT_DIR / "exp006_summary.json"
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out["unlock_e5"], indent=1))
    print(f"written -> {path}")


# ---------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["daily", "dailyx", "report"])
    args = ap.parse_args()
    if args.cmd == "daily":
        run_daily(OUT_DIR / "exp006_results_daily.json")
    elif args.cmd == "dailyx":
        run_dailyx(OUT_DIR / "exp006_results_dailyx.json")
    else:
        run_report()


if __name__ == "__main__":
    main()
