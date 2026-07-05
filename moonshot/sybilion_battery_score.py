"""Sybilion battery — score settled Sybilion jobs vs the committed naive baselines.

Spec: moonshot/sybilion_battery_spec.md section 8.

Reads:  data/moonshot/sybilion_battery/origin_*.json  (runner artifacts)
        moonshot/sybilion_battery_baseline_scores.json (committed baselines)
Writes: moonshot/sybilion_battery_scores.json (committed; includes Sybilion
        quantile grids + all metrics + DM tests so results are reproducible)

Metrics identical to the baseline script: CRPS (19-level quantile approx),
pinball p10/p50/p90, MASE(p50, season_length=1), 80% band coverage.
DM: one-sided (Sybilion better), HLN small-sample correction, Newey-West HAC
lag >= 6 on per-origin mean-CRPS differentials (3-month forecast overlap
between adjacent quarterly origins).
"""

from __future__ import annotations

import glob
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from moonshot.eval import (  # noqa: E402
    crps_quantile,
    diebold_mariano,
    mase,
    pinball_loss,
)

ART_DIR = ROOT / "data" / "moonshot" / "sybilion_battery"
BASELINES_PATH = ROOT / "moonshot" / "sybilion_battery_baseline_scores.json"
OUT_PATH = ROOT / "moonshot" / "sybilion_battery_scores.json"

TAUS = [round(0.05 * k, 2) for k in range(1, 20)]


def score_sybilion(artifact: dict, base_entry: dict) -> dict:
    """Score one origin's Sybilion forecast with the same metrics as baselines."""
    fs = artifact["forecast"]["data"]["forecast_series"]
    target_months = base_entry["target_months"]
    realized = np.array([base_entry["realized"][m] for m in target_months])

    qmat = np.empty((len(target_months), len(TAUS)))
    quantiles_out: dict[str, dict[str, float]] = {}
    for i, tm in enumerate(target_months):
        # artifact months are YYYY-MM-DD
        node = None
        for k, v in fs.items():
            if k[:7] == tm:
                node = v
                break
        if node is None:
            raise KeyError(f"forecast month {tm} missing in artifact")
        q = node["quantile_forecast"]
        by_tau = {round(float(t), 2): float(v) for t, v in q.items()}
        for j, tau in enumerate(TAUS):
            qmat[i, j] = by_tau[tau]
        quantiles_out[tm] = {f"{t:.2f}": by_tau[t] for t in TAUS}

    # train series for MASE scale: reconstruct from baseline meta is not stored;
    # use the full price series truncated at origin.
    series = json.loads((ROOT / "eu_ets_monthly_prices.json").read_text())
    train = np.array([v for k, v in sorted(series.items())
                      if k[:7] <= base_entry["last_train_month"]], dtype=float)
    assert train.size == base_entry["train_len"]

    crps_pw = crps_quantile(realized, qmat, taus=TAUS, pointwise=True)
    p50 = qmat[:, TAUS.index(0.50)]
    q10 = qmat[:, TAUS.index(0.10)]
    q90 = qmat[:, TAUS.index(0.90)]
    return {
        "crps_by_h": [float(x) for x in crps_pw],
        "crps_mean": float(np.mean(crps_pw)),
        "pinball_p10": pinball_loss(realized, q10, 0.10),
        "pinball_p50": pinball_loss(realized, p50, 0.50),
        "pinball_p90": pinball_loss(realized, q90, 0.90),
        "mase_p50": mase(realized, p50, train, season_length=1),
        "n_inside_80": int(np.sum((realized >= q10) & (realized <= q90))),
        "quantiles": quantiles_out,
    }


def main() -> None:
    base = json.loads(BASELINES_PATH.read_text())
    baseline_names = base["meta"]["baselines"]

    artifacts = {}
    for p in sorted(glob.glob(str(ART_DIR / "origin_*.json"))):
        a = json.loads(Path(p).read_text())
        artifacts[a["origin"]] = a

    if not artifacts:
        raise SystemExit("no settled artifacts found")

    origins = [o for o in base["meta"]["origins"] if o in artifacts]
    print(f"scoring {len(origins)} origins: {origins}")

    per_origin = {}
    for o in origins:
        be = base["origins"][o]
        syb = score_sybilion(artifacts[o], be)
        per_origin[o] = {
            "sybilion": syb,
            "baselines_crps_mean": {n: (be["baselines"][n]["crps_mean"] if be["baselines"][n] else None)
                                    for n in baseline_names},
            "cost_cents": artifacts[o].get("eur_cents_final"),
            "job_id": artifacts[o].get("job_id"),
            "validation_issues": artifacts[o].get("validation_issues", []),
        }

    # ── aggregates ────────────────────────────────────────────────────
    def agg(get):
        return float(np.mean([get(per_origin[o]) for o in origins]))

    syb_crps = np.array([per_origin[o]["sybilion"]["crps_mean"] for o in origins])
    summary: dict = {
        "sybilion": {
            "crps_mean": float(syb_crps.mean()),
            "pinball_p10": agg(lambda r: r["sybilion"]["pinball_p10"]),
            "pinball_p50": agg(lambda r: r["sybilion"]["pinball_p50"]),
            "pinball_p90": agg(lambda r: r["sybilion"]["pinball_p90"]),
            "mase_p50": agg(lambda r: r["sybilion"]["mase_p50"]),
            "cover80": float(np.mean([per_origin[o]["sybilion"]["n_inside_80"] / 6 for o in origins])),
        },
        "baselines": {},
        "dm_tests": {},
    }
    for n in baseline_names:
        bvals, cov, pin10, pin50, pin90, ms = [], [], [], [], [], []
        for o in origins:
            b = base["origins"][o]["baselines"][n]
            if b is None:
                continue
            bvals.append(b["crps_mean"])
            cov.append(b["n_inside_80"] / 6)
            pin10.append(b["pinball_p10"]); pin50.append(b["pinball_p50"]); pin90.append(b["pinball_p90"])
            ms.append(b["mase_p50"])
        summary["baselines"][n] = {
            "crps_mean": float(np.mean(bvals)),
            "pinball_p10": float(np.mean(pin10)),
            "pinball_p50": float(np.mean(pin50)),
            "pinball_p90": float(np.mean(pin90)),
            "mase_p50": float(np.mean(ms)),
            "cover80": float(np.mean(cov)),
        }

    # best baseline by pooled CRPS on the SCORED origins
    best_name = min(summary["baselines"], key=lambda n: summary["baselines"][n]["crps_mean"])
    summary["best_baseline"] = best_name
    summary["crps_ratio_vs_best"] = summary["sybilion"]["crps_mean"] / summary["baselines"][best_name]["crps_mean"]

    # Pooled pointwise DM (primary at small n_origins): concatenate the 6
    # per-horizon CRPS values of every origin (chronological), Sybilion vs
    # baseline. Adjacent monthly origins overlap 5/6 target months, so the
    # pooled differential series is strongly dependent up to index distance
    # ~6 -> NW-HAC max_lag=6 covers within-origin (h=1..6) and cross-origin
    # same-target-month dependence; HLN with h=6.
    summary["dm_pooled"] = {}
    syb_pw = np.concatenate([np.asarray(per_origin[o]["sybilion"]["crps_by_h"], dtype=float)
                             for o in origins])
    for n in baseline_names:
        bl_pw, syb_sel = [], []
        for o in origins:
            b = base["origins"][o]["baselines"][n]
            if b is None:
                continue
            bl_pw.extend(b["crps_by_h"])
            syb_sel.extend(per_origin[o]["sybilion"]["crps_by_h"])
        bl_pw = np.asarray(bl_pw, dtype=float)
        syb_sel = np.asarray(syb_sel, dtype=float)
        if bl_pw.size < 8:
            continue
        try:
            dm = diebold_mariano(syb_sel, bl_pw, horizon=6, alternative="less", max_lag=6)
            dm_rev = diebold_mariano(syb_sel, bl_pw, horizon=6, alternative="greater", max_lag=6)
            summary["dm_pooled"][n] = {
                "n_points": int(bl_pw.size),
                "mean_d": dm.mean_d,
                "dm_stat_hln": dm.statistic,
                "p_one_sided": dm.p_value,
                "p_one_sided_baseline_better": dm_rev.p_value,
                "max_lag": dm.max_lag,
            }
        except ValueError as e:
            summary["dm_pooled"][n] = {"error": str(e)}

    # DM on per-origin mean CRPS, one-sided (sybilion better), HAC lag 6
    for n in baseline_names:
        bl = np.array([base["origins"][o]["baselines"][n]["crps_mean"]
                       if base["origins"][o]["baselines"][n] else np.nan for o in origins])
        mask = ~np.isnan(bl)
        if mask.sum() < 3:
            continue
        try:
            dm = diebold_mariano(syb_crps[mask], bl[mask], horizon=6,
                                 alternative="less", max_lag=6)
            dm_rev = diebold_mariano(syb_crps[mask], bl[mask], horizon=6,
                                     alternative="greater", max_lag=6)
            summary["dm_tests"][n] = {
                "n_origins": int(mask.sum()),
                "mean_d": dm.mean_d,
                "dm_stat_hln": dm.statistic,
                "p_one_sided": dm.p_value,
                "p_one_sided_baseline_better": dm_rev.p_value,
                "max_lag": dm.max_lag,
            }
        except ValueError as e:
            summary["dm_tests"][n] = {"error": str(e)}

    out = {
        "meta": {
            "generated": date.today().isoformat(),
            "origins_scored": origins,
            "n_origins": len(origins),
            "n_points": 6 * len(origins),
            "taus": TAUS,
            "notes": (
                "Interim if n_origins < 21. DM one-sided (Sybilion better), HLN, "
                "NW-HAC lag 6 on per-origin mean CRPS. Contamination caveat: "
                "truncation cannot exclude lookahead via Sybilion signal index / "
                "pretraining; PASS = upper bound on live skill, FAIL conclusive."
            ),
        },
        "per_origin": per_origin,
        "summary": summary,
    }
    OUT_PATH.write_text(json.dumps(out, indent=1))

    # ── printed table ─────────────────────────────────────────────────
    names = ["sybilion"] + baseline_names
    print(f"\n{'origin':8s} {'syb':>8s} " + " ".join(f"{n[:14]:>14s}" for n in baseline_names) + "   (mean CRPS; * = best)")
    for o in origins:
        row = [per_origin[o]["sybilion"]["crps_mean"]] + [
            base["origins"][o]["baselines"][n]["crps_mean"] if base["origins"][o]["baselines"][n] else np.nan
            for n in baseline_names]
        b = int(np.nanargmin(row))
        cells = [f"{v:8.3f}{'*' if i == b else ' '}" for i, v in enumerate(row)]
        print(f"{o:8s} " + " ".join(cells))
    print("\npooled (mean of per-origin means):")
    for n in names:
        s = summary["sybilion"] if n == "sybilion" else summary["baselines"][n]
        print(f"  {n:20s} CRPS {s['crps_mean']:7.3f}  pin10 {s['pinball_p10']:6.3f} "
              f"pin50 {s['pinball_p50']:6.3f} pin90 {s['pinball_p90']:6.3f} "
              f"MASE {s['mase_p50']:6.3f}  cover80 {s['cover80']:.3f}")
    print(f"\nbest baseline: {best_name}; CRPS ratio syb/best = {summary['crps_ratio_vs_best']:.4f}")
    for n, dm in summary.get("dm_pooled", {}).items():
        if "error" in dm:
            print(f"  DM-pooled vs {n}: {dm['error']}")
        else:
            print(f"  DM-pooled vs {n}: T={dm['n_points']} mean_d={dm['mean_d']:+.4f} "
                  f"HLN={dm['dm_stat_hln']:+.3f} p(syb better)={dm['p_one_sided']:.4f} "
                  f"p(baseline better)={dm['p_one_sided_baseline_better']:.4f}")
    for n, dm in summary["dm_tests"].items():
        if "error" in dm:
            print(f"  DM vs {n}: {dm['error']}")
        else:
            print(f"  DM vs {n}: n={dm['n_origins']} mean_d={dm['mean_d']:+.4f} "
                  f"HLN={dm['dm_stat_hln']:+.3f} p(syb better)={dm['p_one_sided']:.4f} "
                  f"p(baseline better)={dm['p_one_sided_baseline_better']:.4f}")
    print(f"\nwritten -> {OUT_PATH}")


if __name__ == "__main__":
    main()
