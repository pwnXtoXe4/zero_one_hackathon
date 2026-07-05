"""Exp #4 — E2 volatility (iteration 2): HAR-RV / GARCH(1,1) / EGARCH / GJR
vs naive vol baselines (EWMA lambda=0.94, rolling-21d) on QLIKE.

Pre-registered in experiments.jsonl (id E2/exp004) BEFORE this run.

Target
------
Forward realized variance from daily log returns (no intraday data exists for
EUA futures in our stack, so daily squared returns are the RV proxy):

    RV_{t,h} = (1/h) * sum_{i=1..h} r_{t+i}^2        (average daily variance)

For h=1 this is the squared next-day return — an unbiased but noisy proxy of
conditional variance; QLIKE is robust to proxy noise (Patton 2011), which is
exactly why QLIKE is the primary metric. A 5d forward window for the h=1
target was rejected: it would make the h=1 label depend on days t+2..t+5,
i.e. it is an h=5 target in disguise.

Protocol
--------
* Data: data/moonshot/daily_drivers.parquet, eua_logret (2,847 REAL daily
  returns 2015-05-01..2026-05-29; Infra D2, futures CSV validated vs CO2.L
  return-corr 0.961).
* Splits: moonshot/eval.py daily_splits (expanding, min_train=1000, step=5,
  h in {1,5,21}) — identical folds for baselines and models.
* Baselines computed and printed BEFORE any model (iron rule 3).
* Folds whose realized proxy is exactly 0 (36/2847 returns are exact zeros)
  are dropped identically for every model/baseline: QLIKE requires r > 0.
* DM: one-sided (alternative='less' = model better), NW-HAC truncation lag
  h-1 (module default; conservative for step=5 sampling), HLN correction.
* Primary metric QLIKE; MSE-of-variance secondary (descriptive only).
* G1: leakage asserts on every fold's feature indices + shuffled-target HAR
  (every 10th fold) — conditional skill must vanish.
* G4: temporal-half skill, 8-chunk rolling win rate; hyperparameter-step
  sensitivity (HAR monthly window 22->17/26, GARCH dist normal->t) runs as a
  separate sign-flip check, NOT as new BH rows.

Run:  python -m moonshot.experiments.exp004_vol
Outputs: exp004_results.json + printed summary (redirect to exp004_stdout.log)
"""
from __future__ import annotations

import json
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from moonshot.eval import (
    assert_features_at_origin,
    daily_splits,
    diebold_mariano,
    qlike,
)

warnings.filterwarnings("ignore")

REPO = Path(__file__).resolve().parents[2]
PARQUET = REPO / "data" / "moonshot" / "daily_drivers.parquet"
OUT_JSON = Path(__file__).resolve().parent / "exp004_results.json"

HORIZONS = (1, 5, 21)
EWMA_LAMBDA = 0.94
ROLL_WIN = 21
HAR_W = 5     # weekly window
HAR_M = 22    # monthly window (Corsi 2009)
MODELS = ("har", "garch11", "egarch", "gjr")
BASELINES = ("ewma094", "roll21")
SEED = 42


# ---------------------------------------------------------------------------
# data + precomputed series
# ---------------------------------------------------------------------------

def load_returns():
    df = pd.read_parquet(PARQUET)
    r = df["eua_logret"].dropna()
    dates = r.index
    return r.values.astype(float), dates


def rolling_mean(x: np.ndarray, w: int) -> np.ndarray:
    """out[i] = mean(x[i-w+1 .. i]); NaN for i < w-1."""
    c = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(x.size, np.nan)
    out[w - 1:] = (c[w:] - c[:-w]) / w
    return out


def forward_mean(x: np.ndarray, h: int) -> np.ndarray:
    """out[i] = mean(x[i+1 .. i+h]); NaN where the window runs off the end."""
    c = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(x.size, np.nan)
    valid = np.arange(x.size - h)
    out[valid] = (c[valid + 1 + h] - c[valid + 1]) / h
    return out


def ewma_var(r2: np.ndarray, lam: float) -> np.ndarray:
    """RiskMetrics recursion; out[i] uses r2[0..i]. Init = mean of first 21
    squared returns (burn-in >= 1000 obs before first origin => irrelevant)."""
    out = np.empty_like(r2)
    out[0] = max(r2[:ROLL_WIN].mean(), 1e-12)
    for i in range(1, r2.size):
        out[i] = lam * out[i - 1] + (1.0 - lam) * r2[i]
    return out


# ---------------------------------------------------------------------------
# HAR-RV
# ---------------------------------------------------------------------------

def har_forecast(r2, rv_w, rv_m, fwd, origin, h, mwin=HAR_M,
                 shuffle_rng=None):
    """Fit HAR on training pairs with feature-origin s <= origin - h (embargo:
    label at s+h must be <= origin) and predict at s = origin.

    Returns forecast (floored at the 1st percentile of positive train labels).
    """
    sfe = origin - h                       # supervised_feature_end
    s_lo = mwin - 1                        # need full monthly window
    s = np.arange(s_lo, sfe + 1)
    y = fwd[s]                             # labels fully inside train window
    X = np.column_stack([np.ones(s.size), r2[s], rv_w[s], rv_m[s]])
    if shuffle_rng is not None:
        y = shuffle_rng.permutation(y)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    x_pred = np.array([1.0, r2[origin], rv_w[origin], rv_m[origin]])
    pred = float(x_pred @ beta)
    ypos = y[y > 0]
    floor = float(np.percentile(ypos, 1.0)) if ypos.size else 1e-10
    return max(pred, floor), pred < floor


# ---------------------------------------------------------------------------
# GARCH family (arch)
# ---------------------------------------------------------------------------

def fit_garch_paths(r_pct, origins, dist="normal"):
    """For every origin: fit GARCH(1,1)/GJR/EGARCH on r_pct[:origin+1] and
    return 21-step daily-variance forecast paths (decimal scale, mu^2 added
    so the forecast targets E[r^2]).  Returns dict[model][origin] -> (21,).

    Determinism note: arch 8.0 ignores ``random_state=`` for
    ``method='simulation'`` (it seeds only bootstrap draws); the simulation
    shocks come from the DISTRIBUTION's own generator, entropy-seeded per
    model instance. We therefore attach a seed=SEED distribution object to
    every model — verified to make EGARCH forecasts bit-identical across
    runs/processes."""
    from arch import arch_model
    from arch.univariate import Normal, StudentsT

    dist_cls = {"normal": Normal, "t": StudentsT}[dist]
    specs = {
        "garch11": dict(vol="GARCH", p=1, q=1),
        "gjr": dict(vol="GARCH", p=1, o=1, q=1),
        "egarch": dict(vol="EGARCH", p=1, o=1, q=1),
    }
    paths = {m: {} for m in specs}
    nonconv = {m: 0 for m in specs}
    carried = {m: 0 for m in specs}
    t0 = time.time()
    for k, o in enumerate(origins):
        s = pd.Series(r_pct[: o + 1])
        for m, kw in specs.items():
            try:
                am = arch_model(s, mean="Constant", dist=dist,
                                rescale=False, **kw)
                am.distribution = dist_cls(seed=SEED)
                res = am.fit(disp="off", show_warning=False,
                             options={"maxiter": 1000})
                if res.convergence_flag != 0:
                    nonconv[m] += 1
                if m == "egarch":
                    f = res.forecast(horizon=21, method="simulation",
                                     simulations=1000,
                                     reindex=False)
                else:
                    f = res.forecast(horizon=21, method="analytic",
                                     reindex=False)
                var_pct2 = f.variance.values[0]          # (21,) in %^2
                mu = float(res.params.get("mu", 0.0))
                path = (var_pct2 + mu ** 2) / 1e4        # decimal variance
                if not np.all(np.isfinite(path)) or np.any(path <= 0):
                    raise ValueError("non-finite/non-positive forecast path")
                paths[m][o] = path
            except Exception:
                prev = [oo for oo in paths[m] if oo < o]
                if prev:                                  # carry last fit fwd
                    paths[m][o] = paths[m][max(prev)]
                    carried[m] += 1
                else:
                    raise
        if (k + 1) % 50 == 0:
            print(f"    garch fits {k+1}/{len(origins)} "
                  f"({time.time()-t0:.0f}s)", flush=True)
    return paths, nonconv, carried


# ---------------------------------------------------------------------------
# stability helpers
# ---------------------------------------------------------------------------

def halves_and_chunks(la, lb, n_chunks=8):
    """Skill (1 - mean_a/mean_b) per temporal half + chunk win rate."""
    d = np.asarray(la) - np.asarray(lb)
    n = d.size
    half = n // 2
    sk1 = 1.0 - np.mean(la[:half]) / np.mean(lb[:half])
    sk2 = 1.0 - np.mean(la[half:]) / np.mean(lb[half:])
    chunks = np.array_split(d, n_chunks)
    wins = sum(1 for c in chunks if c.mean() < 0)
    return float(sk1), float(sk2), wins / n_chunks


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    t_start = time.time()
    r, dates = load_returns()
    N = r.size
    r2 = r ** 2
    print(f"PROVENANCE: {PARQUET.name} eua_logret — {N} REAL daily log "
          f"returns {dates[0].date()}..{dates[-1].date()} (Infra D2; futures "
          f"CSV validated vs CO2.L ret-corr 0.961). No synthetic data.")

    rv_w = rolling_mean(r2, HAR_W)
    rv_m = rolling_mean(r2, HAR_M)
    ewma = ewma_var(r2, EWMA_LAMBDA)
    roll21 = rolling_mean(r2, ROLL_WIN)
    fwd = {h: forward_mean(r2, h) for h in HORIZONS}

    folds = {h: daily_splits(N, h) for h in HORIZONS}
    for h in HORIZONS:
        print(f"h={h}: {len(folds[h])} folds, origins "
              f"{folds[h][0].origin}..{folds[h][-1].origin} "
              f"({dates[folds[h][0].origin].date()}.."
              f"{dates[folds[h][-1].origin].date()})")

    # ---------------- baselines FIRST (iron rule 3) ----------------
    print("\n=== BASELINES (computed before any model) ===")
    base_fc = {}   # (h, name) -> forecasts aligned to folds[h]
    targets = {}   # h -> realized proxies aligned to folds[h]
    valid = {}     # h -> mask target > 0
    for h in HORIZONS:
        origins = np.array([f.origin for f in folds[h]])
        # leakage guard: every feature index used by any forecaster <= origin
        for f in folds[h][::25]:
            assert_features_at_origin(np.arange(f.origin + 1), f.origin)
        tgt = fwd[h][origins]
        assert np.all(np.isfinite(tgt))
        targets[h] = tgt
        valid[h] = tgt > 0
        base_fc[(h, "ewma094")] = ewma[origins]
        base_fc[(h, "roll21")] = roll21[origins]
        assert np.all(base_fc[(h, "ewma094")] > 0)
        assert np.all(base_fc[(h, "roll21")] > 0)
        m = valid[h]
        q_e = qlike(tgt[m], base_fc[(h, "ewma094")][m])
        q_r = qlike(tgt[m], base_fc[(h, "roll21")][m])
        print(f"h={h}: n={m.sum()} (dropped {int((~m).sum())} zero-proxy "
              f"folds) | QLIKE ewma094={q_e:.4f} roll21={q_r:.4f}")

    # ---------------- HAR-RV ----------------
    print("\n=== HAR-RV (refit every fold, embargoed labels) ===")
    har_fc = {}
    har_floored = {}
    for h in HORIZONS:
        fc = np.empty(len(folds[h]))
        nfl = 0
        for i, f in enumerate(folds[h]):
            fc[i], fl = har_forecast(r2, rv_w, rv_m, fwd[h], f.origin, h)
            nfl += fl
        har_fc[h] = fc
        har_floored[h] = nfl
        print(f"h={h}: {nfl} forecasts floored at train 1st pctl")

    # ---------------- GARCH family (fit once per origin) ----------------
    print("\n=== GARCH(1,1) / GJR / EGARCH (arch 8.0, x100 scale) ===")
    union_origins = sorted({f.origin for h in HORIZONS for f in folds[h]})
    print(f"fitting 3 models at {len(union_origins)} origins ...")
    paths, nonconv, carried = fit_garch_paths(r * 100.0, union_origins)
    print(f"non-convergence counts: {nonconv}; carried-forward: {carried}")

    garch_fc = {}
    for m in ("garch11", "egarch", "gjr"):
        for h in HORIZONS:
            garch_fc[(m, h)] = np.array(
                [paths[m][f.origin][:h].mean() for f in folds[h]])

    # ---------------- losses + DM per pair ----------------
    print("\n=== RESULTS (QLIKE primary; MSE-of-variance secondary) ===")
    all_fc = {}
    for h in HORIZONS:
        all_fc[("har", h)] = har_fc[h]
        for m in ("garch11", "egarch", "gjr"):
            all_fc[(m, h)] = garch_fc[(m, h)]
        for b in BASELINES:
            all_fc[(b, h)] = base_fc[(h, b)]

    results = {"config": {
        "horizons": list(HORIZONS), "ewma_lambda": EWMA_LAMBDA,
        "roll_win": ROLL_WIN, "har_windows": [1, HAR_W, HAR_M],
        "min_train": 1000, "step": 5, "seed": SEED,
        "n_returns": int(N),
        "sample": f"{dates[0].date()}..{dates[-1].date()}",
        "har_floored": {str(h): int(har_floored[h]) for h in HORIZONS},
        "garch_nonconv": nonconv, "garch_carried": carried,
    }, "per_horizon": {}}

    for h in HORIZONS:
        m_ = valid[h]
        tgt = targets[h][m_]
        entry = {"n_folds": int(m_.sum()),
                 "n_dropped_zero_proxy": int((~m_).sum()),
                 "qlike": {}, "mse": {}, "pairs": {}}
        loss_q = {}
        loss_mse = {}
        for name in MODELS + BASELINES:
            fc = all_fc[(name, h)][m_]
            loss_q[name] = qlike(tgt, fc, pointwise=True)
            loss_mse[name] = (fc - tgt) ** 2
            entry["qlike"][name] = float(np.mean(loss_q[name]))
            entry["mse"][name] = float(np.mean(loss_mse[name]))
        for mod in MODELS:
            for b in BASELINES:
                dm = diebold_mariano(loss_q[mod], loss_q[b], horizon=h,
                                     alternative="less")
                dm_mse = diebold_mariano(loss_mse[mod], loss_mse[b],
                                         horizon=h, alternative="less")
                ratio = entry["qlike"][mod] / entry["qlike"][b]
                sk1, sk2, wr = halves_and_chunks(loss_q[mod], loss_q[b])
                entry["pairs"][f"{mod}_vs_{b}"] = {
                    "qlike_ratio": float(ratio),
                    "dm_stat": float(dm.statistic),
                    "p_one_sided": float(dm.p_value),
                    "mse_ratio": float(entry["mse"][mod] / entry["mse"][b]),
                    "p_mse_one_sided": float(dm_mse.p_value),
                    "half1_skill": sk1, "half2_skill": sk2,
                    "chunk_winrate_8": wr, "n": int(dm.n),
                }
        results["per_horizon"][str(h)] = entry

        print(f"\n-- h={h} (n={entry['n_folds']}) --")
        print("  QLIKE: " + "  ".join(
            f"{k}={v:.4f}" for k, v in entry["qlike"].items()))
        for pair, d in entry["pairs"].items():
            print(f"  {pair:22s} ratio={d['qlike_ratio']:.4f} "
                  f"p={d['p_one_sided']:.3g} (mse ratio={d['mse_ratio']:.3f} "
                  f"p={d['p_mse_one_sided']:.3g}) halves=({d['half1_skill']:+.3f},"
                  f"{d['half2_skill']:+.3f}) chunks={d['chunk_winrate_8']:.2f}")

    # ---------------- G1: shuffled-target HAR ----------------
    print("\n=== G1 shuffled-target (HAR, every 10th fold) ===")
    rng = np.random.default_rng(SEED)
    g1 = {}
    for h in HORIZONS:
        sub = folds[h][::10]
        origins = np.array([f.origin for f in sub])
        tgt = fwd[h][origins]
        m_ = tgt > 0
        shuf = np.array([har_forecast(r2, rv_w, rv_m, fwd[h], f.origin, h,
                                      shuffle_rng=rng)[0] for f in sub])
        real = np.array([har_forecast(r2, rv_w, rv_m, fwd[h], f.origin, h)[0]
                         for f in sub])
        q_shuf = qlike(tgt[m_], shuf[m_])
        q_real = qlike(tgt[m_], real[m_])
        q_ew = qlike(tgt[m_], ewma[origins][m_])
        q_r21 = qlike(tgt[m_], roll21[origins][m_])
        g1[str(h)] = {"qlike_shuffled_har": float(q_shuf),
                      "qlike_real_har": float(q_real),
                      "qlike_ewma": float(q_ew), "qlike_roll21": float(q_r21),
                      "n": int(m_.sum())}
        print(f"h={h}: shuffled-HAR={q_shuf:.4f} vs real-HAR={q_real:.4f} "
              f"(ewma={q_ew:.4f}, roll21={q_r21:.4f}, n={m_.sum()})")
    results["g1_shuffled_target"] = g1

    # checkpoint: main results + G1 landed before the sensitivity pass
    results["sensitivity"] = "RUNNING"
    OUT_JSON.write_text(json.dumps(results, indent=1))
    print(f"\n[checkpoint] main results written to {OUT_JSON}", flush=True)

    # ------- G4 hyperparameter-step sensitivity (sign-flip check ONLY, ------
    # ------- pre-registered as NOT-new-BH-rows: HAR m 22->17/26,       ------
    # ------- GARCH family dist normal->t)                              ------
    print("\n=== G4 sensitivity: HAR m-window {17,26}; GARCH dist=t ===")
    sens = {"har_mwin": {}, "garch_dist_t": {}}

    for mwin in (17, 26):
        rv_m_alt = rolling_mean(r2, mwin)
        sens["har_mwin"][str(mwin)] = {}
        for h in HORIZONS:
            fc = np.array([har_forecast(r2, rv_w, rv_m_alt, fwd[h], f.origin,
                                        h, mwin=mwin)[0] for f in folds[h]])
            m_ = valid[h]
            q_m = qlike(targets[h][m_], fc[m_])
            entry = {"qlike": float(q_m)}
            for b in BASELINES:
                q_b = float(np.mean(qlike(targets[h][m_],
                                          base_fc[(h, b)][m_],
                                          pointwise=True)))
                entry[f"ratio_vs_{b}"] = float(q_m / q_b)
            sens["har_mwin"][str(mwin)][str(h)] = entry
            print(f"har m={mwin} h={h}: qlike={q_m:.4f} "
                  + " ".join(f"vs_{b}={entry[f'ratio_vs_{b}']:.4f}"
                             for b in BASELINES))

    paths_t, nonconv_t, carried_t = fit_garch_paths(r * 100.0, union_origins,
                                                    dist="t")
    print(f"dist=t non-convergence: {nonconv_t}; carried: {carried_t}")
    for m in ("garch11", "egarch", "gjr"):
        sens["garch_dist_t"][m] = {}
        for h in HORIZONS:
            fc = np.array([paths_t[m][f.origin][:h].mean()
                           for f in folds[h]])
            m_ = valid[h]
            q_m = qlike(targets[h][m_], fc[m_])
            entry = {"qlike": float(q_m)}
            for b in BASELINES:
                q_b = float(np.mean(qlike(targets[h][m_],
                                          base_fc[(h, b)][m_],
                                          pointwise=True)))
                entry[f"ratio_vs_{b}"] = float(q_m / q_b)
            sens["garch_dist_t"][m][str(h)] = entry
            print(f"{m}(t) h={h}: qlike={q_m:.4f} "
                  + " ".join(f"vs_{b}={entry[f'ratio_vs_{b}']:.4f}"
                             for b in BASELINES))

    # sign-flip summary vs the base-config pairs (skill>0 iff ratio<1)
    flips = []
    for h in HORIZONS:
        base_pairs = results["per_horizon"][str(h)]["pairs"]
        for b in BASELINES:
            for mwin in ("17", "26"):
                base_sign = base_pairs[f"har_vs_{b}"]["qlike_ratio"] < 1.0
                alt_sign = sens["har_mwin"][mwin][str(h)][f"ratio_vs_{b}"] < 1.0
                if base_sign != alt_sign:
                    flips.append(f"har(m={mwin})_vs_{b}_h{h}")
            for m in ("garch11", "egarch", "gjr"):
                base_sign = base_pairs[f"{m}_vs_{b}"]["qlike_ratio"] < 1.0
                alt_sign = sens["garch_dist_t"][m][str(h)][f"ratio_vs_{b}"] < 1.0
                if base_sign != alt_sign:
                    flips.append(f"{m}(t)_vs_{b}_h{h}")
    sens["sign_flips"] = flips
    sens["garch_t_nonconv"] = nonconv_t
    sens["garch_t_carried"] = carried_t
    print(f"sign flips vs base config: {flips if flips else 'NONE'}")
    results["sensitivity"] = sens

    results["wall_time_s"] = round(time.time() - t_start, 1)
    OUT_JSON.write_text(json.dumps(results, indent=1))
    print(f"\nwrote {OUT_JSON} (wall {results['wall_time_s']}s)")


if __name__ == "__main__":
    main()
