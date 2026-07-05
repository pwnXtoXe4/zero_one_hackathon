"""Skeptic V-iter2 — adversarial replication of tonight's iteration-2b claims.

Fresh, independent evaluation code for every headline number (positive or
negative) of Exp #4 (E2 vol), Exp #5 (E4 classical floor), Exp #6 (E3 bands),
Exp #7 (E6 regime overlay) and the Sybilion battery pilot. Where a model
refit is required, the model call goes through the same library (that IS the
model definition) but ALL scoring, splitting, DM inference and alignment is
re-implemented here from scratch (no imports from moonshot.eval or the
experiment scripts for those paths, except where explicitly noted as a
"regeneration" rather than an independent check).

Legs (subcommands): e2 | e4 | e3 | e6 | syb | bh
Each leg merges its section into moonshot/experiments/skeptic_iter2.json.

Leakage hunts (task spec):
  * E2 : RV target windows overlapping features / baselines
  * E3 : conformal calibration touching test; Chronos context crossing origins
  * E4 : drift/sigma estimated on train only (structural + numeric replication)
  * E6 : regime episode/label look-ahead; base-rate-staleness confound
  * SYB: battery scoring vs actuals alignment; baselines-committed-before-jobs
DM inputs verified to be pointwise losses on identical (aligned) splits.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
EXP = ROOT / "moonshot" / "experiments"
OUT = EXP / "skeptic_iter2.json"

TAUS = [round(0.05 * k, 2) for k in range(1, 20)]


# ---------------------------------------------------------------------------
# fresh shared machinery (independent of moonshot/eval.py)
# ---------------------------------------------------------------------------

def my_origins(n: int, h: int, min_train: int = 1000, step: int = 5) -> list[int]:
    out, o = [], min_train - 1
    while o + h <= n - 1:
        out.append(o)
        o += step
    return out


def my_dm(la, lb, h_units: int, max_lag: int | None = None) -> dict:
    """Hand-rolled DM: NW-Bartlett HAC (gammas/T), HLN factor, t(T-1), one-sided
    'a better' p. Written from the paper formulas, not copied from eval.py."""
    d = np.asarray(la, float) - np.asarray(lb, float)
    T = d.size
    lag = (h_units - 1) if max_lag is None else int(max_lag)
    lag = max(0, min(lag, T - 1))
    dd = d - d.mean()
    lrv = float(dd @ dd) / T
    for j in range(1, lag + 1):
        lrv += 2.0 * (1.0 - j / (lag + 1.0)) * (float(dd[j:] @ dd[:-j]) / T)
    lrv = max(lrv, 0.0)
    se = math.sqrt(lrv / T)
    stat = d.mean() / se if se > 0 else (0.0 if d.mean() == 0 else math.copysign(math.inf, d.mean()))
    hln = math.sqrt((T + 1 - 2 * h_units + h_units * (h_units - 1) / T) / T)
    stat_h = stat * hln
    p = float(sstats.t.cdf(stat_h, T - 1))
    return {"mean_a": float(np.mean(la)), "mean_b": float(np.mean(lb)),
            "ratio": float(np.mean(la) / np.mean(lb)),
            "stat_hln": float(stat_h), "p_one_sided": p, "n": int(T), "lag": lag}


def my_pinball(y: float, q: float, tau: float) -> float:
    d = y - q
    return max(tau * d, (tau - 1.0) * d)


def my_crps_row(y: float, qrow: np.ndarray) -> float:
    return 2.0 * float(np.mean([my_pinball(y, q, t) for q, t in zip(qrow, TAUS)]))


def my_qlike(r, f):
    r, f = np.asarray(r, float), np.asarray(f, float)
    x = r / f
    return x - np.log(x) - 1.0


def merge_out(section: str, payload: dict) -> None:
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    data[section] = payload
    OUT.write_text(json.dumps(data, indent=1))
    print(f"[merged section '{section}' -> {OUT.name}]")


def close(a, b, tol):
    return abs(a - b) <= tol


# ---------------------------------------------------------------------------
# E2 — exp004 volatility
# ---------------------------------------------------------------------------

def leg_e2():
    t0 = time.time()
    landed = json.loads((EXP / "exp004_results.json").read_text())
    df = pd.read_parquet(ROOT / "data/moonshot/daily_drivers.parquet")
    r = df["eua_logret"].dropna().values.astype(float)
    N = r.size
    r2 = r ** 2
    print(f"[e2] N={N} returns; exact zeros in series: {int((r2 == 0).sum())}")

    # forward RV target (fresh)
    c = np.concatenate([[0.0], np.cumsum(r2)])

    def fwd_rv(o, h):
        return (c[o + 1 + h] - c[o + 1]) / h

    # baselines (fresh)
    ewma = np.empty(N)
    ewma[0] = max(r2[:21].mean(), 1e-12)
    for i in range(1, N):
        ewma[i] = 0.94 * ewma[i - 1] + 0.06 * r2[i]
    roll21 = np.full(N, np.nan)
    cs = np.concatenate([[0.0], np.cumsum(r2)])
    roll21[20:] = (cs[21:] - cs[:-21]) / 21

    # leakage probe A: target uses only returns strictly after origin
    probe = []
    rng = np.random.default_rng(0)
    for h in (1, 5, 21):
        for o in rng.choice(my_origins(N, h), 5, replace=False):
            manual = float(np.mean(r2[o + 1: o + 1 + h]))
            probe.append(abs(manual - fwd_rv(o, h)))
    print(f"[e2][G1-probe] target-vs-manual max|diff| = {max(probe):.3e} "
          "(target = r2[origin+1..origin+h] only)")

    # leakage probe B: EWMA at origin from truncated series == full-series value
    trunc_diff = 0.0
    for o in (1200, 1800, 2400):
        e = max(r2[:21].mean(), 1e-12)
        for i in range(1, o + 1):
            e = 0.94 * e + 0.06 * r2[i]
        trunc_diff = max(trunc_diff, abs(e - ewma[o]))
    print(f"[e2][G1-probe] EWMA truncated-recursion max|diff| = {trunc_diff:.3e}")

    # HAR (fresh implementation of the registered definition)
    def rollm(x, w):
        cc = np.concatenate([[0.0], np.cumsum(x)])
        out = np.full(x.size, np.nan)
        out[w - 1:] = (cc[w:] - cc[:-w]) / w
        return out

    rv_w, rv_m = rollm(r2, 5), rollm(r2, 22)

    def har_fc(o, h):
        s = np.arange(21, o - h + 1)
        y = np.array([fwd_rv(si, h) for si in s])
        X = np.column_stack([np.ones(s.size), r2[s], rv_w[s], rv_m[s]])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        pred = float(np.array([1.0, r2[o], rv_w[o], rv_m[o]]) @ beta)
        ypos = y[y > 0]
        return max(pred, float(np.percentile(ypos, 1.0)))

    # GARCH refits (model = library definition; scoring is mine)
    from arch import arch_model
    from arch.univariate import Normal

    origins_by_h = {h: my_origins(N, h) for h in (1, 5, 21)}
    union = sorted({o for h in (1, 5, 21) for o in origins_by_h[h]})
    print(f"[e2] refitting garch11+gjr at {len(union)} origins ...")
    r_pct = r * 100.0
    paths = {"garch11": {}, "gjr": {}}
    nonconv = {"garch11": 0, "gjr": 0}
    for k, o in enumerate(union):
        s = pd.Series(r_pct[: o + 1])
        for m, kw in (("garch11", dict(vol="GARCH", p=1, q=1)),
                      ("gjr", dict(vol="GARCH", p=1, o=1, q=1))):
            am = arch_model(s, mean="Constant", dist="normal", rescale=False, **kw)
            am.distribution = Normal(seed=42)
            res = am.fit(disp="off", show_warning=False, options={"maxiter": 1000})
            if res.convergence_flag != 0:
                nonconv[m] += 1
            f = res.forecast(horizon=21, method="analytic", reindex=False)
            mu = float(res.params.get("mu", 0.0))
            paths[m][o] = (f.variance.values[0] + mu ** 2) / 1e4
        if (k + 1) % 100 == 0:
            print(f"    {k+1}/{len(union)} ({time.time()-t0:.0f}s)", flush=True)
    print(f"[e2] nonconvergence: {nonconv}")

    # EGARCH determinism spot-check (one origin, two seeded fits)
    o = union[len(union) // 2]
    vals = []
    for _ in range(2):
        am = arch_model(pd.Series(r_pct[: o + 1]), mean="Constant", dist="normal",
                        rescale=False, vol="EGARCH", p=1, o=1, q=1)
        am.distribution = Normal(seed=42)
        res = am.fit(disp="off", show_warning=False, options={"maxiter": 1000})
        f = res.forecast(horizon=21, method="simulation", simulations=1000, reindex=False)
        vals.append(f.variance.values[0].copy())
    egarch_det = float(np.max(np.abs(vals[0] - vals[1])))
    print(f"[e2] EGARCH seeded-distribution determinism (1 origin, 2 runs): max|diff| = {egarch_det:.3e}")

    section = {"n_returns": int(N),
               "probe_target_maxdiff": float(max(probe)),
               "probe_ewma_trunc_maxdiff": float(trunc_diff),
               "egarch_seeded_determinism_maxdiff": egarch_det,
               "garch_nonconv": nonconv, "pairs": {}, "verdicts": {}}

    for h in (1, 5, 21):
        oo = np.array(origins_by_h[h])
        tgt = np.array([fwd_rv(o, h) for o in oo])
        mask = tgt > 0
        n_drop = int((~mask).sum())
        fcs = {
            "har": np.array([har_fc(o, h) for o in oo]),
            "garch11": np.array([paths["garch11"][o][:h].mean() for o in oo]),
            "gjr": np.array([paths["gjr"][o][:h].mean() for o in oo]),
            "ewma094": ewma[oo],
            "roll21": roll21[oo],
        }
        losses = {k: my_qlike(tgt[mask], v[mask]) for k, v in fcs.items()}
        lentry = landed["per_horizon"][str(h)]
        print(f"\n[e2] h={h} n={int(mask.sum())} dropped={n_drop} "
              f"(landed n={lentry['n_folds']} dropped={lentry['n_dropped_zero_proxy']})")
        for mod in ("har", "garch11", "gjr"):
            for b in ("ewma094", "roll21"):
                mine = my_dm(losses[mod], losses[b], h)
                land = lentry["pairs"][f"{mod}_vs_{b}"]
                ok = close(mine["ratio"], land["qlike_ratio"], 5e-4) and \
                    close(mine["p_one_sided"], land["p_one_sided"], max(1e-3, 0.1 * land["p_one_sided"]))
                section["pairs"][f"{mod}_vs_{b}_h{h}"] = {
                    "my_ratio": mine["ratio"], "landed_ratio": land["qlike_ratio"],
                    "my_p": mine["p_one_sided"], "landed_p": land["p_one_sided"],
                    "match": bool(ok)}
                print(f"    {mod:8s} vs {b:8s}: mine ratio={mine['ratio']:.4f} p={mine['p_one_sided']:.4g} | "
                      f"landed {land['qlike_ratio']:.4f} p={land['p_one_sided']:.4g} "
                      f"{'MATCH' if ok else '** MISMATCH **'}")
        section["verdicts"][f"h{h}"] = {"n": int(mask.sum()), "n_dropped": n_drop,
                                        "landed_n": lentry["n_folds"]}

    section["wall_s"] = round(time.time() - t0, 1)
    merge_out("e2", section)


# ---------------------------------------------------------------------------
# E4 — exp005 classical floor
# ---------------------------------------------------------------------------

def leg_e4():
    t0 = time.time()
    bl = json.loads((EXP / "exp005_baselines_daily.json").read_text())["records"]
    md = json.loads((EXP / "exp005_results_daily.json").read_text())["records"]
    summ = json.loads((EXP / "exp005_summary.json").read_text())
    df = pd.read_parquet(ROOT / "data/moonshot/daily_drivers.parquet")
    y = df["eua_settle"].to_numpy(float)
    N = y.size

    # fresh rw_drift_log recompute on ALL folds
    z = np.array([sstats.norm.ppf(t) for t in TAUS])
    section = {"rw_drift_log": {}, "auto_ets_dm": {}, "auto_ets_subset_check": {},
               "floor_check": {}}
    for h in (1, 5, 21):
        oo = my_origins(N, h)
        mine = []
        for o in oo:
            ly = np.log(y[: o + 1])
            d = np.diff(ly)
            mu, sg = float(np.mean(d)), float(np.std(d, ddof=1))
            qrow = np.exp(ly[-1] + h * mu + z * sg * math.sqrt(h))
            mine.append(my_crps_row(float(y[o + h]), qrow))
        mine = np.array(mine)
        slot = bl["rw_drift_log"][str(h)]
        land = np.array(slot["crps"])
        assert list(slot["origins"]) == oo, "origin grids differ"
        dmax = float(np.max(np.abs(mine - land)))
        section["rw_drift_log"][str(h)] = {
            "n": len(oo), "my_mean": float(mine.mean()), "landed_mean": float(land.mean()),
            "pointwise_maxdiff": dmax}
        print(f"[e4] rw_drift_log h={h}: my CRPS {mine.mean():.4f} vs landed {land.mean():.4f} "
              f"(pointwise max|diff| {dmax:.2e}, n={len(oo)})")

    # AutoETS: rerun every 5th origin, compare pointwise to landed artifact
    from statsforecast.models import AutoETS
    omap: dict[int, list[int]] = {}
    for h in (1, 5, 21):
        for o in my_origins(N, h):
            omap.setdefault(o, []).append(h)
    sub = sorted(omap.keys())[::5]
    LEVELS = list(range(10, 100, 10))
    worst = {str(h): 0.0 for h in (1, 5, 21)}
    n_cmp = {str(h): 0 for h in (1, 5, 21)}
    for o in sub:
        hlist = omap[o]
        model = AutoETS(season_length=1)
        model.fit(y[: o + 1])
        pred = model.predict(h=max(hlist), level=LEVELS)
        for h in hlist:
            vals = {0.50: float(pred["mean"][h - 1])}
            for lv in LEVELS:
                a = round((1 - lv / 100) / 2, 2)
                vals[a] = float(pred[f"lo-{lv}"][h - 1])
                vals[round(1 - a, 2)] = float(pred[f"hi-{lv}"][h - 1])
            qrow = np.sort(np.array([vals[t] for t in TAUS]))
            crps = my_crps_row(float(y[o + h]), qrow)
            slot = md["auto_ets"][str(h)]
            idx = slot["origins"].index(o)
            worst[str(h)] = max(worst[str(h)], abs(crps - slot["crps"][idx]))
            n_cmp[str(h)] += 1
    section["auto_ets_subset_check"] = {"n_compared": n_cmp, "pointwise_maxdiff": worst}
    print(f"[e4] AutoETS rerun subset (every 5th origin): compared {n_cmp}, max|diff| {worst}")

    # DM re-derivation from landed pointwise (own DM, fold-unit horizon)
    for mname, rows in (("auto_arima", ("E4a", "E4b", "E4c")),
                        ("auto_ets", ("E4d", "E4e", "E4f")),
                        ("auto_theta", ("E4g", "E4h", "E4i"))):
        for h, rid in zip((1, 5, 21), rows):
            a = {o: c for o, c in zip(md[mname][str(h)]["origins"], md[mname][str(h)]["crps"])}
            b = {o: c for o, c in zip(bl["rw_drift_log"][str(h)]["origins"], bl["rw_drift_log"][str(h)]["crps"])}
            common = sorted(set(a) & set(b))
            mine = my_dm([a[o] for o in common], [b[o] for o in common], max(1, math.ceil(h / 5)))
            land_p = summ["daily"]["models"][mname][str(h)]["dm"]["p_one_sided"]
            land_r = summ["daily"]["models"][mname][str(h)]["dm"]["ratio"]
            ok = close(mine["ratio"], land_r, 5e-5) and close(mine["p_one_sided"], land_p, 1e-4)
            section["auto_ets_dm"][rid] = {"model": mname, "h": h, "my_ratio": mine["ratio"],
                                           "my_p": mine["p_one_sided"], "landed_p": land_p,
                                           "match": bool(ok)}
            print(f"[e4] {rid} {mname} h={h}: my ratio={mine['ratio']:.4f} p={mine['p_one_sided']:.4g} "
                  f"| landed {land_r:.4f} p={land_p:.4g} {'MATCH' if ok else '** MISMATCH **'}")

    # floor numbers
    fl = summ["floor"]["daily"]
    myfloor = {"1": float(np.mean(bl["rw_drift_log"]["1"]["crps"])),
               "5": float(np.mean(md["auto_ets"]["5"]["crps"])),
               "21": float(np.mean(md["auto_ets"]["21"]["crps"]))}
    for h in ("1", "5", "21"):
        section["floor_check"][h] = {"landed": fl[h]["floor_crps_e3_must_beat"], "mine": myfloor[h],
                                     "match": bool(close(fl[h]["floor_crps_e3_must_beat"], myfloor[h], 1e-6))}
    print(f"[e4] floor check: {section['floor_check']}")
    section["wall_s"] = round(time.time() - t0, 1)
    merge_out("e4", section)


# ---------------------------------------------------------------------------
# E3 — exp006 bands (conformal fresh recompute + Chronos subset rerun)
# ---------------------------------------------------------------------------

def leg_e3():
    t0 = time.time()
    daily = json.loads((EXP / "exp006_results_daily.json").read_text())["records"]
    dailyx = json.loads((EXP / "exp006_results_dailyx.json").read_text())["records"]
    bl5 = json.loads((EXP / "exp005_baselines_daily.json").read_text())["records"]
    md5 = json.loads((EXP / "exp005_results_daily.json").read_text())["records"]
    summ6 = json.loads((EXP / "exp006_summary.json").read_text())
    df = pd.read_parquet(ROOT / "data/moonshot/daily_drivers.parquet")
    y = df["eua_settle"].to_numpy(float)
    N = y.size
    section = {"conformal": {}, "dm_rows": {}, "chronos_subset_check": {},
               "coverage_check": {}, "unlock_check": None}

    # (1) conformal_rw fresh recompute (train-residuals-only by construction)
    for h in (1, 5, 21):
        oo = my_origins(N, h)
        mine = []
        for o in oo:
            ly = np.log(y[: o + 1])
            e = np.sort(ly[h:] - ly[:-h])          # every residual resolves <= origin
            n = e.size
            row = np.empty(len(TAUS))
            for j, tau in enumerate(TAUS):
                k = math.floor((n + 1) * tau) if tau < 0.5 else math.ceil((n + 1) * tau)
                row[j] = e[min(max(k, 1), n) - 1]
            qrow = float(y[o]) * np.exp(row)
            mine.append(my_crps_row(float(y[o + h]), qrow))
        mine = np.array(mine)
        slot = daily["conformal_rw"][str(h)]
        land = np.array(slot["crps"])
        assert list(slot["origins"]) == oo
        dmax = float(np.max(np.abs(mine - land)))
        section["conformal"][str(h)] = {"my_mean": float(mine.mean()),
                                        "landed_mean": float(land.mean()),
                                        "pointwise_maxdiff": dmax, "n": len(oo)}
        print(f"[e3] conformal_rw h={h}: my CRPS {mine.mean():.4f} vs landed {land.mean():.4f} "
              f"(max|diff| {dmax:.2e})")

    # (2) all 12 DM rows re-derived from landed pointwise with my own DM
    rows = [("E3a", daily, "chronos2_zs", bl5, "rw_drift_log", 1),
            ("E3b", daily, "chronos2_zs", bl5, "rw_drift_log", 5),
            ("E3c", daily, "chronos2_zs", bl5, "rw_drift_log", 21),
            ("E3d", daily, "chronos2_zs", md5, "auto_ets", 1),
            ("E3e", daily, "chronos2_zs", md5, "auto_ets", 5),
            ("E3f", daily, "chronos2_zs", md5, "auto_ets", 21),
            ("E3g", daily, "conformal_rw", bl5, "rw_drift_log", 1),
            ("E3h", daily, "conformal_rw", bl5, "rw_drift_log", 5),
            ("E3i", daily, "conformal_rw", bl5, "rw_drift_log", 21),
            ("E3j", dailyx, "chronos2_cov", dailyx, "chronos2_zs_sub", 1),
            ("E3k", dailyx, "chronos2_cov", dailyx, "chronos2_zs_sub", 5),
            ("E3l", dailyx, "chronos2_cov", dailyx, "chronos2_zs_sub", 21)]
    for rid, ms, m, bs, b, h in rows:
        a = {o: c for o, c in zip(ms[m][str(h)]["origins"], ms[m][str(h)]["crps"])}
        bb = {o: c for o, c in zip(bs[b][str(h)]["origins"], bs[b][str(h)]["crps"])}
        common = sorted(set(a) & set(bb))
        mine = my_dm([a[o] for o in common], [bb[o] for o in common], max(1, math.ceil(h / 5)))
        land = summ6["bh_rows"][rid]
        ok = close(mine["ratio"], land["ratio"], 5e-5) and close(mine["p_one_sided"], land["p_one_sided"], 1e-4)
        section["dm_rows"][rid] = {"my_ratio": mine["ratio"], "my_p": mine["p_one_sided"],
                                   "landed_ratio": land["ratio"], "landed_p": land["p_one_sided"],
                                   "n": mine["n"], "match": bool(ok)}
        print(f"[e3] {rid}: my ratio={mine['ratio']:.4f} p={mine['p_one_sided']:.4g} | "
              f"landed {land['ratio']:.4f} p={land['p_one_sided']:.4g} {'MATCH' if ok else '** MISMATCH **'}")

    # unlock rule re-evaluation from my own numbers
    unlock = any(section["dm_rows"][rid]["my_ratio"] < 1.0 and section["dm_rows"][rid]["my_p"] < 0.05
                 for rid in ("E3a", "E3e", "E3f"))
    section["unlock_check"] = {"my_unlock": bool(unlock),
                               "landed_unlock": summ6["unlock_e5"]["unlocked"],
                               "match": bool(unlock == summ6["unlock_e5"]["unlocked"])}
    print(f"[e3] E5 unlock: mine={unlock} landed={summ6['unlock_e5']['unlocked']}")

    # (3) coverage recompute from landed indicator arrays
    for m in ("chronos2_zs", "conformal_rw"):
        for h in (1, 5, 21):
            slot = daily[m][str(h)]
            c80, c90 = float(np.mean(slot["in80"])), float(np.mean(slot["in90"]))
            land = summ6["models"][m][str(h)]
            section["coverage_check"][f"{m}_h{h}"] = {
                "cov80": c80, "cov90": c90,
                "match": bool(close(c80, land["cov80"], 1e-9) and close(c90, land["cov90"], 1e-9))}

    # (4) Chronos-2 zero-shot rerun on every 10th origin — context ends at origin
    try:
        from chronos import BaseChronosPipeline
        pipe = BaseChronosPipeline.from_pretrained("amazon/chronos-2", device_map="cpu")
        omap: dict[int, list[int]] = {}
        for h in (1, 5, 21):
            for o in my_origins(N, h):
                omap.setdefault(o, []).append(h)
        sub = sorted(omap.keys())[::10]
        worst = {str(h): 0.0 for h in (1, 5, 21)}
        ncmp = {str(h): 0 for h in (1, 5, 21)}
        B = 32
        for b0 in range(0, len(sub), B):
            chunk = sub[b0: b0 + B]
            ctxs = [y[: o + 1] for o in chunk]          # context ends AT origin
            q, _ = pipe.predict_quantiles(ctxs, prediction_length=21, quantile_levels=TAUS)
            arr = np.sort(np.stack([t.numpy()[0] for t in q]), axis=-1)
            for i, o in enumerate(chunk):
                for h in omap[o]:
                    crps = my_crps_row(float(y[o + h]), arr[i, h - 1])
                    slot = daily["chronos2_zs"][str(h)]
                    idx = slot["origins"].index(o)
                    worst[str(h)] = max(worst[str(h)], abs(crps - slot["crps"][idx]))
                    ncmp[str(h)] += 1
        section["chronos_subset_check"] = {"n_compared": ncmp, "pointwise_maxdiff": worst,
                                           "note": "my contexts end exactly at origin; equality with landed "
                                                   "values implies the landed run used the same origin-clipped context"}
        print(f"[e3] chronos subset: compared {ncmp}, max|diff| {worst}")
    except Exception as exc:  # noqa: BLE001
        section["chronos_subset_check"] = {"error": repr(exc)}
        print(f"[e3] chronos rerun FAILED: {exc!r}")

    section["wall_s"] = round(time.time() - t0, 1)
    merge_out("e3", section)


# ---------------------------------------------------------------------------
# E6 — exp007 regime overlay
# ---------------------------------------------------------------------------

def leg_e6():
    t0 = time.time()
    landed = json.loads((EXP / "exp007_results.json").read_text())
    from moonshot.experiments.exp007_regime_overlay import (
        TAIL, H, N_SIM, SEED, bootstrap_cv, bsadf_endpoint, psy_min_window,
        rolling_bsadf, focus_triggers, rolling_any,
    )
    from statsmodels.tsa.stattools import adfuller

    df = pd.read_parquet(ROOT / "data/moonshot/daily_drivers.parquet")
    settle = df["eua_settle"].to_numpy(float)
    dates = df.index
    logp = np.log(settle)
    w = psy_min_window(TAIL)
    section = {}

    # (1) INDEPENDENT kernel check vs statsmodels adfuller (external reference)
    rng = np.random.RandomState(7)
    worst_sup = 0.0
    for t_idx in rng.randint(TAIL - 1, len(settle), size=4):
        win = logp[t_idx - TAIL + 1: t_idx + 1]
        sup = -np.inf
        for s in range(0, TAIL - w + 1):
            stat = adfuller(win[s:], maxlag=0, regression="c", autolag=None)[0]
            sup = max(sup, stat)
        theirs = bsadf_endpoint(win, w)
        worst_sup = max(worst_sup, abs(sup - theirs))
    section["adfuller_sup_maxdiff"] = float(worst_sup)
    print(f"[e6][G1-indep] endpoint-BSADF vs statsmodels-adfuller sup (4 windows): "
          f"max|diff| = {worst_sup:.3e}")

    # (2) regenerate flags/cv deterministically; verify counts + look-ahead probe
    bsadf_full = rolling_bsadf(logp, TAIL, w)
    cv = bootstrap_cv(TAIL, w, N_SIM, SEED)
    a0 = TAIL - 1
    bsadf = bsadf_full[a0:]
    adates = dates[a0:]
    flag = bsadf > cv[0.95]
    cv_match = all(close(cv[k], landed["psy"]["cv"][f"{k:.2f}"], 1e-9) for k in (0.90, 0.95, 0.99))
    print(f"[e6] cv regen match: {cv_match}; flags: {int(flag.sum())}/{flag.size}")

    # look-ahead probe: flag_t recomputed from data truncated AT t (3 draws)
    worst_tr = 0.0
    for t_full in np.random.RandomState(123).randint(TAIL - 1, len(settle), size=3):
        v = rolling_bsadf(logp[: t_full + 1], TAIL, w)[t_full]
        worst_tr = max(worst_tr, abs(v - bsadf_full[t_full]))
    section["flag_truncation_maxdiff"] = float(worst_tr)
    print(f"[e6][G1-probe] flag from truncated series (3 draws): max|diff| = {worst_tr:.3e}")

    # (3) fresh walk-forward (own code): labels, embargo, Laplace conditionals
    trig = focus_triggers(settle)
    focus_recent = rolling_any(trig, H)[a0:]
    section["focus_triggers"] = [str(d.date()) for d in dates[trig]]
    Nf = flag.size
    fl_cs = np.concatenate([[0], np.cumsum(flag.astype(int))])
    Y = np.zeros(Nf, int)
    label_ok = np.zeros(Nf, bool)
    for t in range(Nf - H):
        Y[t] = 1 if (fl_cs[t + H + 1] - fl_cs[t + 1]) > 0 else 0   # flags in (t, t+H]
        label_ok[t] = True

    def lap(k, n):
        return (k + 1.0) / (n + 2.0)

    rows = []
    for o in my_origins(Nf, H):
        fe = o - H
        if not label_ok[o]:
            continue
        hist = np.arange(0, fe + 1)
        hist = hist[label_ok[hist]]
        yh = Y[hist]
        p_base = lap(yh.sum(), yh.size)
        m1 = flag[hist] == flag[o]
        p_m1 = lap(yh[m1].sum(), m1.sum())
        m2 = m1 & (focus_recent[hist] == focus_recent[o])
        p_m2 = lap(yh[m2].sum(), m2.sum())
        # rolling 504d base rate (skeptic sensitivity — recency-only model)
        histr = hist[hist > fe - 504]
        p_roll = lap(Y[histr].sum(), histr.size)
        rows.append((o, int(Y[o]), p_base, p_m1, p_m2, p_roll, int(flag[o])))

    o_idx = np.array([r[0] for r in rows])
    yv = np.array([r[1] for r in rows], float)
    p_base = np.array([r[2] for r in rows])
    p_m1 = np.array([r[3] for r in rows])
    p_m2 = np.array([r[4] for r in rows])
    p_roll = np.array([r[5] for r in rows])
    fl_o = np.array([r[6] for r in rows])
    br = {k: (v - yv) ** 2 for k, v in
          (("base", p_base), ("m1", p_m1), ("m2", p_m2), ("roll", p_roll))}

    # compare with landed pointwise dump
    pw = landed["pointwise_cv95"]
    same_dates = [str(d.date()) for d in adates[o_idx]] == pw["origin_dates"]
    dm1 = float(np.max(np.abs(p_m1 - np.array(pw["p_m1"])))) if same_dates else np.nan
    dbase = float(np.max(np.abs(p_base - np.array(pw["p_base"])))) if same_dates else np.nan
    dy = int(np.sum(yv != np.array(pw["y"]))) if same_dates else -1
    section["pointwise_reconciliation"] = {
        "same_origin_dates": bool(same_dates), "y_mismatches": dy,
        "p_base_maxdiff": dbase, "p_m1_maxdiff": dm1}
    print(f"[e6] fresh WF vs landed dump: dates_match={same_dates} y_mism={dy} "
          f"maxdiff p_base={dbase:.2e} p_m1={dm1:.2e}")

    tests = {"E6a": my_dm(br["m1"], br["base"], H),
             "E6b": my_dm(br["m2"], br["base"], H),
             "E6c": my_dm(br["m2"], br["m1"], H)}
    for k, v in tests.items():
        land = landed["primary_cv95"]["tests"][{"E6a": "E6a_m1_vs_base", "E6b": "E6b_m2_vs_base",
                                                "E6c": "E6c_m2_vs_m1"}[k]]
        ok = close(v["ratio"], land["ratio"], 5e-4) and close(v["p_one_sided"], land["p_one_sided"], 1e-3)
        print(f"[e6] {k}: my ratio={v['ratio']:.4f} p={v['p_one_sided']:.4g} | "
              f"landed {land['ratio']:.4f} p={land['p_one_sided']:.4g} {'MATCH' if ok else '** MISMATCH **'}")
        v["landed_ratio"], v["landed_p"], v["match"] = land["ratio"], land["p_one_sided"], bool(ok)
    section["tests"] = tests

    # (4) SKEPTIC sensitivity: base-rate staleness confound
    sens = {"roll_base_vs_expanding_base": my_dm(br["roll"], br["base"], H),
            "m1_vs_roll_base": my_dm(br["m1"], br["roll"], H)}
    for k, v in sens.items():
        print(f"[e6][skeptic] {k}: ratio={v['ratio']:.4f} p={v['p_one_sided']:.4g} "
              f"(Brier {v['mean_a']:.4f} vs {v['mean_b']:.4f})")
    # descriptive: where does m1's edge live?
    m0 = fl_o == 0
    sens["unflagged_origins"] = {"n": int(m0.sum()),
                                 "brier_m1": float(br["m1"][m0].mean()),
                                 "brier_base": float(br["base"][m0].mean()),
                                 "brier_roll": float(br["roll"][m0].mean())}
    sens["flagged_origins"] = {"n": int((~m0).sum()),
                               "brier_m1": float(br["m1"][~m0].mean()),
                               "brier_base": float(br["base"][~m0].mean()),
                               "brier_roll": float(br["roll"][~m0].mean())}
    section["skeptic_base_rate"] = sens

    # (5) E6d onset re-derivation (fresh)
    flag_recent = rolling_any(flag, H)
    eligible = ~flag_recent
    warn = bsadf > cv[0.90]
    orows = []
    for o in my_origins(Nf, H):
        fe = o - H
        if not label_ok[o] or not eligible[o]:
            continue
        hist = np.arange(0, fe + 1)
        hist = hist[label_ok[hist] & eligible[hist]]
        if hist.size < 30:
            continue
        yh = Y[hist]
        pb = lap(yh.sum(), yh.size)
        m = warn[hist] == warn[o]
        pw_ = lap(yh[m].sum(), m.sum())
        orows.append((int(Y[o]), pb, pw_))
    yo = np.array([r[0] for r in orows], float)
    onset = my_dm((np.array([r[2] for r in orows]) - yo) ** 2,
                  (np.array([r[1] for r in orows]) - yo) ** 2, H)
    land_on = landed["E6d_onset"]
    onset["landed_p"] = land_on["p_one_sided"]
    onset["match"] = bool(close(onset["ratio"], land_on["ratio"], 5e-4)
                          and close(onset["p_one_sided"], land_on["p_one_sided"], 1e-3))
    print(f"[e6] E6d: my ratio={onset['ratio']:.4f} p={onset['p_one_sided']:.4g} | "
          f"landed {land_on['ratio']:.4f} p={land_on['p_one_sided']:.4g} "
          f"{'MATCH' if onset['match'] else '** MISMATCH **'}")
    section["E6d"] = onset

    section["wall_s"] = round(time.time() - t0, 1)
    merge_out("e6", section)


# ---------------------------------------------------------------------------
# SYB — battery pilot scoring / alignment / commit-order
# ---------------------------------------------------------------------------

def leg_syb():
    t0 = time.time()
    scores = json.loads((ROOT / "moonshot/sybilion_battery_scores.json").read_text())
    base = json.loads((ROOT / "moonshot/sybilion_battery_baseline_scores.json").read_text())
    series = json.loads((ROOT / "eu_ets_monthly_prices.json").read_text())
    section = {}

    o = "2025-10"
    be = base["origins"][o]
    # (1) actuals alignment: realized == real series at target months
    real_ok = all(close(be["realized"][m], float(series[[k for k in series if k[:7] == m][0]]), 1e-9)
                  for m in be["target_months"])
    months_ok = be["target_months"] == ["2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04"]
    train_ok = (be["last_train_month"] == "2025-10" and be["train_len"] ==
                sum(1 for k in series if k[:7] <= "2025-10"))
    section["alignment"] = {"realized_match_series": bool(real_ok),
                            "target_months_ok": bool(months_ok),
                            "train_len_ok": bool(train_ok)}
    print(f"[syb] alignment: realized={real_ok} months={months_ok} train_len={train_ok}")

    # (2) recompute Sybilion CRPS from stored quantiles with my own CRPS
    syb = scores["per_origin"][o]["sybilion"]
    my_pw = []
    for m in be["target_months"]:
        qrow = np.array([syb["quantiles"][m][f"{t:.2f}"] for t in TAUS])
        my_pw.append(my_crps_row(be["realized"][m], qrow))
    my_mean = float(np.mean(my_pw))
    d_syb = float(np.max(np.abs(np.array(my_pw) - np.array(syb["crps_by_h"]))))
    print(f"[syb] my sybilion CRPS {my_mean:.4f} vs landed {syb['crps_mean']:.4f} (max|diff| {d_syb:.2e})")

    # (3) recompute seasonal_naive_m12 baseline from scratch
    train = np.array([v for k, v in sorted(series.items()) if k[:7] <= o], float)
    resid = train[12:] - train[:-12]
    my_b = []
    for h in range(1, 7):
        point = float(train[train.size + h - 12 - 1])
        qrow = point + np.array([np.quantile(resid, t) for t in TAUS])
        my_b.append(my_crps_row(be["realized"][be["target_months"][h - 1]], np.sort(qrow)))
    b_land = be["baselines"]["seasonal_naive_m12"]["crps_by_h"]
    d_b = float(np.max(np.abs(np.array(my_b) - np.array(b_land))))
    my_ratio = my_mean / float(np.mean(my_b))
    section["pilotA"] = {"my_syb_crps": my_mean, "landed_syb_crps": syb["crps_mean"],
                         "syb_pointwise_maxdiff": d_syb,
                         "my_seasonal_crps": float(np.mean(my_b)),
                         "seasonal_pointwise_maxdiff": d_b,
                         "my_ratio_vs_best": my_ratio,
                         "landed_ratio": scores["summary"]["crps_ratio_vs_best"],
                         "match": bool(close(my_ratio, scores["summary"]["crps_ratio_vs_best"], 1e-6))}
    print(f"[syb] seasonal m12 recompute max|diff| {d_b:.2e}; my ratio {my_ratio:.4f} "
          f"vs landed {scores['summary']['crps_ratio_vs_best']:.4f}")

    # (4) commit-before-submission order (git timestamps vs spend log)
    def commit_iso(h):
        return subprocess.run(["git", "show", "-s", "--format=%cI", h], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()

    log = [json.loads(line) for line in (ROOT / "moonshot/sybilion_battery_spend_log.jsonl").read_text().splitlines()]
    first_submit = min(e["ts"] for e in log if e["event"] == "job_submitted")
    batch2_submits = [e["ts"] for e in log if e["event"] == "job_submitted" and e["origin"] in ("2025-08", "2025-09", "2025-11")]
    section["commit_order"] = {
        "baselines_commit_d5c040a": commit_iso("d5c040a"),
        "first_submission_utc": first_submit,
        "baselines2_commit_e23900a": commit_iso("e23900a"),
        "batch2_first_submit_utc": min(batch2_submits) if batch2_submits else None,
    }
    print(f"[syb] commit order: {section['commit_order']}")
    section["wall_s"] = round(time.time() - t0, 1)
    merge_out("syb", section)


# ---------------------------------------------------------------------------
# BH — full-family pass over every registered raw p tonight
# ---------------------------------------------------------------------------

def leg_bh():
    from moonshot.eval import benjamini_hochberg
    fam: dict[str, float] = {}
    for line in (ROOT / "experiments.jsonl").read_text().splitlines():
        rec = json.loads(line)
        pv = rec.get("bh_family_pvalues") or rec.get("bh_family_rows")
        if isinstance(pv, dict):
            fam.update({k: float(v) for k, v in pv.items()})
    keys = sorted(fam)
    p = np.array([fam[k] for k in keys])
    rej, adj = benjamini_hochberg(p, q=0.10)

    # own BH reimplementation (step-up, scan all ranks)
    order = np.argsort(p)
    m = p.size
    passing = [i for i in range(m) if p[order][i] <= (i + 1) * 0.10 / m]
    kmax = max(passing) + 1 if passing else 0
    my_rej = np.zeros(m, bool)
    my_rej[order[:kmax]] = True
    agree = bool(np.array_equal(rej, my_rej))

    survivors = [k for k, r in zip(keys, rej) if r]
    dropped_provisional = [k for k in ("E2l", "E2p", "E2t", "E2x", "E6b") if k not in survivors]
    print(f"[bh] m={m} survivors at q=0.10: {survivors}")
    print(f"[bh] module-vs-own-BH agree: {agree}")

    # sensitivity: family grows by 2 battery rows (worst case p=0.5 fillers)
    p2 = np.concatenate([p, [0.5, 0.5]])
    rej2, _ = benjamini_hochberg(p2, q=0.10)
    surv2 = [k for k, r in zip(keys, rej2[: m]) if r]
    section = {"m": int(m), "survivors": survivors,
               "provisional_claims_now_dropped": dropped_provisional,
               "own_bh_agrees_with_module": agree,
               "sensitivity_m_plus2": {"m": int(m + 2), "survivors": surv2},
               "family": {k: fam[k] for k in keys}}
    merge_out("bh", section)


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    leg = sys.argv[1] if len(sys.argv) > 1 else "all"
    legs = {"e2": leg_e2, "e4": leg_e4, "e3": leg_e3, "e6": leg_e6,
            "syb": leg_syb, "bh": leg_bh}
    if leg == "all":
        for fn in legs.values():
            fn()
    else:
        legs[leg]()
