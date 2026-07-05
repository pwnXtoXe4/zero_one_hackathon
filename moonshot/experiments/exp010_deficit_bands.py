"""Exp #10 -- T5 EUTL deficit bands (WHAT axis), iteration 3.

Pre-registered in experiments.jsonl row id "T5/exp010" BEFORE this run.

Target: installation-level EU-ETS net compliance position
    net(i,T) = verified_emissions(i,T) - free_allocation(i,T)
Annual walk-forward, pooled across installations. OOS target years 2014-2023.

Models (registered):
    b0  naive net persistence          net_hat = ve(T-1) - fa(T-1)
    b1  fa-aware persistence           net_hat = ve(T-1) - fa(T)      [baseline]
    b2  sector-trend naive             ve_hat  = ve(T-1) * g_sector(T-1)
    m0  log-Gaussian persistence band  q_tau = ve(T-1)*exp(z_tau*sigma) - fa(T)
    m1  pooled empirical-ratio band    q_tau = ve(T-1)*Q_tau(ratios)   - fa(T)
    m2  size-conditional ratio band    (buckets [0,10kt),[10kt,100kt),[100kt,inf))

Hypotheses: T5a coverage gate (m1 cov80 in [.72,.88] AND cov90 in [.85,.95]);
T5b b1<b0 MAE; T5c b2<b1 MAE; T5d m1<m0 CRPS; T5e m2<m1 CRPS.
Inference: DM-HLN one-sided on PER-TARGET-YEAR mean loss differentials
(T=10 clusters, horizon=1, max_lag=0; max_lag=1 sensitivity). UNDERPOWERED
by construction -- floor-setting experiment.

Iron rule 3: baselines (b0, b1, m0) are computed and dumped to
exp010_baselines.json BEFORE b2/m1/m2 are evaluated.

Run:  python -m moonshot.experiments.exp010_deficit_bands
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from moonshot import eval as mev  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "data" / "moonshot" / "eutl_compliance.parquet"
OUTDIR = Path(__file__).resolve().parent
RESULTS = OUTDIR / "exp010_results.json"
BASELINES = OUTDIR / "exp010_baselines.json"

TAUS = np.round(np.arange(0.05, 0.951, 0.05), 2)  # 19 quantiles p05..p95
TARGET_YEARS = list(range(2014, 2024))            # 10 OOS clusters
CAL_START = 2006                                   # first pair target year
BUCKETS = [0.0, 10_000.0, 100_000.0, np.inf]       # pre-registered m2 cuts
SEED = 42


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------
# Data prep
# ---------------------------------------------------------------------------

def load_panel():
    df = pd.read_parquet(PANEL)
    st = df[(~df.is_aircraft) & (~df.is_maritime)].copy()
    ve = st.pivot_table(index="installation_id", columns="year",
                        values="verified_emissions", aggfunc="first")
    fa_full = st.pivot_table(index="installation_id", columns="year",
                             values="free_allocation", aggfunc="first")
    # REAL published allocation path incl. 2024/2025 (ve has no 2024+ column)
    fa_path_mt = {int(y): float(fa_full[y].sum() / 1e6)
                  for y in fa_full.columns if 2013 <= y <= 2025}
    fa = fa_full.reindex(index=ve.index, columns=ve.columns).fillna(0.0)
    # sector string per installation (constant over time; take first)
    sector = st.groupby("installation_id")["sector"].first()
    sector = sector.reindex(ve.index)
    return ve, fa, sector, fa_path_mt


def calibration_pairs(ve: pd.DataFrame, target_year: int):
    """All pooled YoY pairs with pair-target year s <= target_year-1.

    Returns ratios (ve[s]/ve[s-1]), base sizes (ve[s-1]) and pair years s.
    Zero-target pairs INCLUDED (ratio 0); zero/absent-base pairs excluded.
    """
    ratios, bases, years = [], [], []
    for s in range(CAL_START, target_year):
        if s - 1 not in ve.columns or s not in ve.columns:
            continue
        base = ve[s - 1].to_numpy()
        tgt = ve[s].to_numpy()
        m = np.isfinite(base) & np.isfinite(tgt) & (base > 0)
        ratios.append(tgt[m] / base[m])
        bases.append(base[m])
        years.append(np.full(int(m.sum()), s))
    r = np.concatenate(ratios)
    b = np.concatenate(bases)
    y = np.concatenate(years)
    # G1 leakage assert: every calibration pair resolves at year <= T-1
    mev.assert_features_at_origin(y, target_year - 1)
    return r, b, y


def sector_growth(ve: pd.DataFrame, sector: pd.Series, target_year: int,
                  min_pairs: int = 30) -> pd.Series:
    """g_s = sector-sum ve(T-1) / sector-sum ve(T-2), installations reporting
    both years; fallback = global growth for sectors with < min_pairs pairs."""
    b, t = target_year - 2, target_year - 1
    base = ve[b]
    tgt = ve[t]
    m = base.notna() & tgt.notna() & (base > 0)
    dfp = pd.DataFrame({"base": base[m], "tgt": tgt[m],
                        "sector": sector[m]})
    g_global = dfp["tgt"].sum() / dfp["base"].sum()
    agg = dfp.groupby("sector").agg(n=("base", "size"), b=("base", "sum"),
                                    t=("tgt", "sum"))
    g = (agg["t"] / agg["b"]).where(agg["n"] >= min_pairs, g_global)
    out = sector.map(g).fillna(g_global)
    return out


# ---------------------------------------------------------------------------
# Band builders (all return (n, 19) quantile matrices on NET position)
# ---------------------------------------------------------------------------

def band_gauss_log(base_ve, fa_t, sigma_log):
    z = sstats.norm.ppf(TAUS)
    q_em = base_ve[:, None] * np.exp(z[None, :] * sigma_log)
    return q_em - fa_t[:, None]


def band_empirical(base_ve, fa_t, cal_ratios):
    qr = np.quantile(cal_ratios, TAUS)
    q_em = base_ve[:, None] * qr[None, :]
    return q_em - fa_t[:, None]


def band_bucketed(base_ve, fa_t, cal_ratios, cal_bases, cuts):
    qmat = np.empty((base_ve.size, TAUS.size))
    cal_bucket = np.digitize(cal_bases, cuts[1:-1])
    eval_bucket = np.digitize(base_ve, cuts[1:-1])
    for k in range(len(cuts) - 1):
        mask_c = cal_bucket == k
        if mask_c.sum() < 100:  # degenerate bucket guard (never expected)
            qr = np.quantile(cal_ratios, TAUS)
        else:
            qr = np.quantile(cal_ratios[mask_c], TAUS)
        rows = eval_bucket == k
        qmat[rows] = base_ve[rows, None] * qr[None, :]
    return qmat - fa_t[:, None]


def check_band(name, qmat):
    if not np.all(np.isfinite(qmat)):
        raise AssertionError(f"{name}: non-finite quantiles")
    if np.any(np.diff(qmat, axis=1) < -1e-9):
        raise AssertionError(f"{name}: quantile crossing")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    ve, fa, sector, fa_path_mt = load_panel()
    log(f"panel: {ve.shape[0]} stationary installations, years "
        f"{ve.columns.min()}..{ve.columns.max()}")

    # per-year state --------------------------------------------------------
    per_year = {}      # metrics
    store = {}         # pointwise arrays for pooled metrics / DM / G4
    excluded = {}

    for T in TARGET_YEARS:
        base = ve[T - 1].to_numpy()
        tgt = ve[T].to_numpy()
        fa_T = fa[T].to_numpy()
        fa_Tm1 = fa[T - 1].to_numpy()
        elig = np.isfinite(base) & np.isfinite(tgt) & (base > 0)
        n_missing = int((np.isfinite(tgt) & ~np.isfinite(base)).sum())
        n_zerobase = int((np.isfinite(tgt) & np.isfinite(base)
                          & (base <= 0)).sum())
        excluded[T] = {"eligible": int(elig.sum()),
                       "target_reported_base_missing": n_missing,
                       "target_reported_base_zero": n_zerobase}

        y_net = tgt[elig] - fa_T[elig]
        b_ve = base[elig]
        b_fa_T = fa_T[elig]
        b_fa_Tm1 = fa_Tm1[elig]

        cal_r, cal_b, cal_y = calibration_pairs(ve, T)

        store[T] = dict(y=y_net, base_ve=b_ve, fa_T=b_fa_T,
                        fa_Tm1=b_fa_Tm1, cal_r=cal_r, cal_b=cal_b,
                        elig_index=ve.index[elig],
                        n_cal=int(cal_r.size))
        per_year[T] = {"n_eval": int(elig.sum()), "n_cal": int(cal_r.size)}

    # ======================================================================
    # PASS 1 -- BASELINES FIRST (iron rule 3): b0, b1, m0
    # ======================================================================
    log("\n=== PASS 1: baselines (b0 naive-net-persistence, b1 fa-aware "
        "persistence, m0 log-Gaussian band) ===")
    for T in TARGET_YEARS:
        s = store[T]
        y = s["y"]
        # point baselines
        f_b0 = (s["base_ve"] - s["fa_Tm1"])
        f_b1 = (s["base_ve"] - s["fa_T"])
        s["ae_b0"] = np.abs(y - f_b0)
        s["ae_b1"] = np.abs(y - f_b1)
        # m0 band: sigma from positive-target calibration log ratios
        pos = s["cal_r"] > 0
        sigma = float(np.std(np.log(s["cal_r"][pos])))
        s["sigma_log"] = sigma
        q_m0 = band_gauss_log(s["base_ve"], s["fa_T"], sigma)
        check_band("m0", q_m0)
        s["q_m0"] = q_m0
        s["crps_m0"] = mev.crps_quantile(y, q_m0, taus=TAUS, pointwise=True)
        per_year[T].update({
            "mae_b0": float(s["ae_b0"].mean()),
            "mae_b1": float(s["ae_b1"].mean()),
            "crps_m0": float(s["crps_m0"].mean()),
            "sigma_log": sigma,
        })
        log(f"  T={T} n={y.size:5d} n_cal={s['n_cal']:6d} "
            f"MAE b0={per_year[T]['mae_b0']:9.1f} b1={per_year[T]['mae_b1']:9.1f} "
            f"CRPS m0={per_year[T]['crps_m0']:9.1f} sigma_log={sigma:.3f}")

    pooled_baselines = {
        "mae_b0": float(np.concatenate([store[T]["ae_b0"] for T in TARGET_YEARS]).mean()),
        "mae_b1": float(np.concatenate([store[T]["ae_b1"] for T in TARGET_YEARS]).mean()),
        "crps_m0": float(np.concatenate([store[T]["crps_m0"] for T in TARGET_YEARS]).mean()),
        "cov_m0": mev.band_coverage(
            np.concatenate([store[T]["y"] for T in TARGET_YEARS]),
            {t: np.concatenate([store[T]["q_m0"][:, i] for T in TARGET_YEARS])
             for i, t in enumerate(TAUS)}),
        "per_year": {str(T): per_year[T] for T in TARGET_YEARS},
    }
    BASELINES.write_text(json.dumps(pooled_baselines, indent=1))
    log(f"baselines written -> {BASELINES.name}: pooled MAE b0="
        f"{pooled_baselines['mae_b0']:.1f} b1={pooled_baselines['mae_b1']:.1f} "
        f"CRPS m0={pooled_baselines['crps_m0']:.1f} "
        f"cov m0={pooled_baselines['cov_m0']}")

    # ======================================================================
    # PASS 2 -- models: b2, m1, m2 (+ shuffled-bucket G1 control)
    # ======================================================================
    log("\n=== PASS 2: models (b2 sector-trend, m1 pooled empirical band, "
        "m2 size-conditional band) ===")
    for T in TARGET_YEARS:
        s = store[T]
        y = s["y"]
        # b2 sector-trend
        g = sector_growth(ve, sector, T).loc[s["elig_index"]].to_numpy()
        f_b2 = s["base_ve"] * g - s["fa_T"]
        s["ae_b2"] = np.abs(y - f_b2)
        # m1 pooled empirical
        q_m1 = band_empirical(s["base_ve"], s["fa_T"], s["cal_r"])
        check_band("m1", q_m1)
        s["q_m1"] = q_m1
        s["crps_m1"] = mev.crps_quantile(y, q_m1, taus=TAUS, pointwise=True)
        # m2 size-conditional
        q_m2 = band_bucketed(s["base_ve"], s["fa_T"], s["cal_r"], s["cal_b"],
                             BUCKETS)
        check_band("m2", q_m2)
        s["q_m2"] = q_m2
        s["crps_m2"] = mev.crps_quantile(y, q_m2, taus=TAUS, pointwise=True)
        # G1 control: shuffled bucket assignment (seed 42) -> skill vanishes
        cal_b_shuf = s["cal_b"].copy()
        rng.shuffle(cal_b_shuf)
        q_m2s = band_bucketed(s["base_ve"], s["fa_T"], s["cal_r"], cal_b_shuf,
                              BUCKETS)
        s["crps_m2shuf"] = mev.crps_quantile(y, q_m2s, taus=TAUS,
                                             pointwise=True)
        per_year[T].update({
            "mae_b2": float(s["ae_b2"].mean()),
            "crps_m1": float(s["crps_m1"].mean()),
            "crps_m2": float(s["crps_m2"].mean()),
            "crps_m2_shuffled_bucket": float(s["crps_m2shuf"].mean()),
        })
        log(f"  T={T} MAE b2={per_year[T]['mae_b2']:9.1f}  "
            f"CRPS m1={per_year[T]['crps_m1']:9.1f} "
            f"m2={per_year[T]['crps_m2']:9.1f} "
            f"m2shuf={per_year[T]['crps_m2_shuffled_bucket']:9.1f}")

    # pooled metrics --------------------------------------------------------
    def pooled(key):
        return np.concatenate([store[T][key] for T in TARGET_YEARS])

    y_all = pooled("y")
    pooled_metrics = {
        "n_pooled": int(y_all.size),
        "mae": {k: float(pooled(f"ae_{k}").mean()) for k in ("b0", "b1", "b2")},
        "crps": {k: float(pooled(f"crps_{k}").mean())
                 for k in ("m0", "m1", "m2", "m2shuf")},
    }
    # coverage + pinball (pooled) for each band
    cov = {}
    pin = {}
    for mk in ("m0", "m1", "m2"):
        qd = {t: np.concatenate([store[T][f"q_{mk}"][:, i]
                                 for T in TARGET_YEARS])
              for i, t in enumerate(TAUS)}
        cov[mk] = mev.band_coverage(y_all, qd)
        pin[mk] = {f"p{int(t*100)}": mev.pinball_loss(y_all, qd[t], t)
                   for t in (0.1, 0.5, 0.9)}
    per_year_cov_m1 = {
        str(T): mev.band_coverage(
            store[T]["y"],
            {t: store[T]["q_m1"][:, i] for i, t in enumerate(TAUS)})
        for T in TARGET_YEARS}

    # ---------------------------------------------------------------------
    # Inference: DM-HLN on per-target-year mean loss differentials (T=10)
    # ---------------------------------------------------------------------
    def yearly(key):
        return np.array([float(store[T][key].mean()) for T in TARGET_YEARS])

    def dm(key_a, key_b, lag=0):
        r = mev.diebold_mariano(yearly(key_a), yearly(key_b), horizon=1,
                                alternative="less", max_lag=lag)
        return r

    tests = {}
    for name, (ka, kb) in {
        "T5b_b1_vs_b0_mae": ("ae_b1", "ae_b0"),
        "T5c_b2_vs_b1_mae": ("ae_b2", "ae_b1"),
        "T5d_m1_vs_m0_crps": ("crps_m1", "crps_m0"),
        "T5e_m2_vs_m1_crps": ("crps_m2", "crps_m1"),
    }.items():
        r0 = dm(ka, kb, lag=0)
        r1 = dm(ka, kb, lag=1)
        pooled_a = float(pooled(ka).mean())
        pooled_b = float(pooled(kb).mean())
        ya, yb = yearly(ka), yearly(kb)
        tests[name] = {
            "pooled_ratio": pooled_a / pooled_b,
            "pooled_a": pooled_a, "pooled_b": pooled_b,
            "p_onesided_lag0": r0.p_value, "dm_stat_lag0": r0.statistic,
            "p_onesided_lag1_sens": r1.p_value,
            "n_year_clusters": r0.n,
            "yearly_win_count": int((ya < yb).sum()),
            "yearly_ratios": [float(a / b) for a, b in zip(ya, yb)],
        }
        log(f"{name}: pooled ratio {tests[name]['pooled_ratio']:.4f} "
            f"p(lag0)={r0.p_value:.4g} p(lag1)={r1.p_value:.4g} "
            f"wins {tests[name]['yearly_win_count']}/10")

    # T5a coverage gate
    t5a = {
        "cov80_pooled": cov["m1"][0.8], "cov90_pooled": cov["m1"][0.9],
        "gate_cov80_in_072_088": bool(0.72 <= cov["m1"][0.8] <= 0.88),
        "gate_cov90_in_085_095": bool(0.85 <= cov["m1"][0.9] <= 0.95),
        "per_year_cov_m1": per_year_cov_m1,
    }
    t5a["pass"] = bool(t5a["gate_cov80_in_072_088"]
                       and t5a["gate_cov90_in_085_095"])
    log(f"T5a coverage gate m1: cov80={t5a['cov80_pooled']:.4f} "
        f"cov90={t5a['cov90_pooled']:.4f} PASS={t5a['pass']}")

    # ---------------------------------------------------------------------
    # G4 stability (for raw passes) + registered sensitivities
    # ---------------------------------------------------------------------
    def halves(key_a, key_b):
        h1 = [T for T in TARGET_YEARS if T <= 2018]
        h2 = [T for T in TARGET_YEARS if T > 2018]
        out = []
        for hy in (h1, h2):
            a = np.concatenate([store[T][key_a] for T in hy]).mean()
            b = np.concatenate([store[T][key_b] for T in hy]).mean()
            out.append(float(1.0 - a / b))
        return {"h1_2014_2018_skill": out[0], "h2_2019_2023_skill": out[1]}

    g4 = {name: halves(ka, kb) for name, (ka, kb) in {
        "T5b_b1_vs_b0_mae": ("ae_b1", "ae_b0"),
        "T5c_b2_vs_b1_mae": ("ae_b2", "ae_b1"),
        "T5d_m1_vs_m0_crps": ("crps_m1", "crps_m0"),
        "T5e_m2_vs_m1_crps": ("crps_m2", "crps_m1"),
    }.items()}

    # m2 bucket-cut sensitivity {5k,50k} and {20k,200k}
    for tag, cuts in {"cuts_5k_50k": [0., 5e3, 5e4, np.inf],
                      "cuts_20k_200k": [0., 2e4, 2e5, np.inf]}.items():
        vals = []
        for T in TARGET_YEARS:
            s = store[T]
            q = band_bucketed(s["base_ve"], s["fa_T"], s["cal_r"], s["cal_b"],
                              cuts)
            vals.append(mev.crps_quantile(s["y"], q, taus=TAUS,
                                          pointwise=True))
        g4.setdefault("m2_sensitivity", {})[tag] = {
            "pooled_crps": float(np.concatenate(vals).mean()),
            "ratio_vs_m1": float(np.concatenate(vals).mean()
                                 / pooled_metrics["crps"]["m1"]),
        }
    # m0 winsorized-sigma sensitivity
    vals = []
    for T in TARGET_YEARS:
        s = store[T]
        pos = s["cal_r"] > 0
        lr = np.log(s["cal_r"][pos])
        lo, hi = np.quantile(lr, [0.01, 0.99])
        sig_w = float(np.std(np.clip(lr, lo, hi)))
        q = band_gauss_log(s["base_ve"], s["fa_T"], sig_w)
        vals.append(mev.crps_quantile(s["y"], q, taus=TAUS, pointwise=True))
    g4["m0_winsor_sigma"] = {
        "pooled_crps": float(np.concatenate(vals).mean()),
        "ratio_vs_m0": float(np.concatenate(vals).mean()
                             / pooled_metrics["crps"]["m0"]),
    }

    # ---------------------------------------------------------------------
    # Deterministic forward component (arithmetic vs band)
    # ---------------------------------------------------------------------
    det = {"per_year_variance_decomposition": {}}
    for T in TARGET_YEARS:
        s = store[T]
        dve = (ve[T] - ve[T - 1]).loc[s["elig_index"]].to_numpy()
        dfa = (fa[T] - fa[T - 1]).loc[s["elig_index"]].to_numpy()
        dnet = dve - dfa
        det["per_year_variance_decomposition"][str(T)] = {
            "var_dve_over_var_dnet": float(np.var(dve) / np.var(dnet)),
            "var_dfa_over_var_dnet": float(np.var(dfa) / np.var(dnet)),
            "frac_installations_dfa_nonzero": float((dfa != 0).mean()),
            "mean_dfa_t": float(dfa.mean()),
        }
    # aggregate REAL free-allocation path (full stationary panel, Mt)
    det["fa_path_Mt_full_stationary_panel"] = {
        str(yy): fa_path_mt[yy] for yy in sorted(fa_path_mt)}
    det["translation_invariance_note"] = (
        "Given published fa(T), the net-position band equals the emissions "
        "band shifted by the known constant -fa(T); pinball/CRPS/coverage are "
        "translation-invariant, so the deficit-band problem IS the emissions-"
        "band problem plus arithmetic. Verified by construction in this "
        "script (all bands built as em-band minus fa(T)).")

    # ---------------------------------------------------------------------
    # dump
    # ---------------------------------------------------------------------
    results = {
        "exp": "exp010 t5-deficit-bands",
        "registered_id": "T5/exp010",
        "seed": SEED,
        "target_years": TARGET_YEARS,
        "taus": TAUS.tolist(),
        "buckets_m2": [b if np.isfinite(b) else None for b in BUCKETS],
        "excluded_counts": {str(k): v for k, v in excluded.items()},
        "per_year": {str(T): per_year[T] for T in TARGET_YEARS},
        "pooled": pooled_metrics,
        "coverage_pooled": {mk: {str(k): v for k, v in cov[mk].items()}
                            for mk in cov},
        "pinball_pooled": pin,
        "T5a_coverage_gate": t5a,
        "dm_tests": tests,
        "g1": {
            "leakage_asserts": "assert_features_at_origin on calibration "
                               "pair years, every target year -- green",
            "band_checks": "finite + monotone quantiles asserted every "
                           "band/year -- green",
            "shuffled_bucket_crps_pooled": pooled_metrics["crps"]["m2shuf"],
            "shuffled_bucket_ratio_vs_m1":
                pooled_metrics["crps"]["m2shuf"] / pooled_metrics["crps"]["m1"],
        },
        "g4": g4,
        "deterministic_component": det,
        "wall_seconds": round(time.time() - t0, 1),
    }
    RESULTS.write_text(json.dumps(results, indent=1))
    log(f"\nresults -> {RESULTS.name}  wall={results['wall_seconds']}s")


if __name__ == "__main__":
    main()
