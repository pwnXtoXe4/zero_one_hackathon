"""Exp #7 — E6 regime overlay (PSY/GSADF explosivity monitor + FOCuS, WHEN-gate).

Monitor (all real-time / online by construction)
------------------------------------------------
PSY endpoint statistic: at each trading day t, BSADF_t = sup over admissible
start points r1 of the right-tailed ADF t-statistic (0 lags, intercept) on
log settle over y[r1..t], where the window is the rolling TAIL=504 trading
days ending at t and sub-windows must be >= min_window = floor(T*(0.01 +
1.8/sqrt(T))) (PSY 2015 r0 rule; = 45 for T=504). This is the standard
real-time PSY bubble monitor with a capped lookback (same convention as the
hardening harness PSY_TAIL=504); the rolling tail keeps the null distribution
of the endpoint statistic constant over time.

Critical values: finite-sample Monte Carlo under the pure random-walk null
(2000 sims of length TAIL, seed 42) of the SAME endpoint statistic ->
scalar cv at 90/95/99%. flag_t = BSADF_t > cv95 (primary).

The ADF kernel is an exact vectorised port of
carbonedge.enhancement.psy_bubble._right_tailed_adf (max_lags=0) — verified
in-script against the original on random sub-windows (assert max|diff|<1e-6).

FOCuS leg: carbonedge.regime_detector.FocusDetector (changepoint_online
NPFocus) fed the daily settle sequentially; daily config return_window=5,
min_observations=60, cooldown_ticks=21, threshold=5.0.
focus_recent_t = any FOCuS trigger within the last 21 trading days (incl. t).

Evaluation (OVERLAY signal quality, not alpha)
----------------------------------------------
Label: Y_t = 1 iff any flag in (t, t+21] (trading days). Each flag_s only
uses data <= s, so Y_t resolves exactly at t+21 = the eval-module test index.

Walk-forward: moonshot.eval.daily_splits(N, h=21) — expanding, min_train=1000,
step=5, purge/embargo = 21 (training labels restricted to s <= origin-21 so
they are fully resolved at decision time).

Models (bucket-conditional frequencies, Laplace (k+1)/(n+2), fit on the
embargoed history only), baselines computed on the same splits FIRST:
  base : unconditional expanding base rate (Laplace)          [baseline]
  M1   : P(Y | psy_flag_t)             2 buckets              [E6a vs base]
  M2   : P(Y | psy_flag_t, focus_recent_t)  4 buckets         [E6b vs base,
                                                               E6c vs M1]
  onset: among days with NO flag in last 21d, P(onset | BSADF_t > cv90)
         vs the eligible-day base rate                        [E6d]
Deterministic persistence p = flag_t is reported descriptively (no test).

Inference: pointwise Brier -> diebold_mariano(horizon=21, alternative='less')
(NW-HAC lag 20 + HLN; conservative — actual fold spacing is 5 days).

G1: split self-validation (eval module), assert_features_at_origin,
shuffled-label control (permute embargoed Y history when fitting M1 — skill
must vanish), online spot-checks (BSADF_t recomputed from a truncated series
must be identical), no NaN forecasts.

Sensitivities (registered as sensitivities, NOT new BH rows): flags at
cv90 / cv99 (label + predictor coherently redefined), TAIL=252 (min_window
31, own bootstrap cv).

Data provenance: data/moonshot/daily_drivers.parquet::eua_settle (Infra D2 —
real exchange futures CSV, 2,848 trading days 2015-04-30..2026-05-29;
validated vs CO2.L return-corr 0.961 from 2021-10). Pre-2021 LEVELS are
unverifiable (exp002 finding): pre-2021 episode dating is descriptive only;
all inferential OOS folds fall in the validated era.

Run:  python -m moonshot.experiments.exp007_regime_overlay
Out:  moonshot/experiments/exp007_results.json (+ stdout report)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from carbonedge.enhancement.psy_bubble import _right_tailed_adf
from carbonedge.regime_detector import FocusConfig, FocusDetector
from moonshot.eval import (
    assert_features_at_origin,
    daily_splits,
    diebold_mariano,
)

REPO = Path(__file__).resolve().parents[2]
DRIVERS = REPO / "data/moonshot/daily_drivers.parquet"
OUT_JSON = REPO / "moonshot/experiments/exp007_results.json"

TAIL = 504                 # rolling lookback for the endpoint BSADF (2 trading years)
H = 21                     # label window / forecast horizon (trading days)
N_SIM = 2000               # bootstrap sims for critical values (PSY 2015 convention)
SEED = 42
SIG_LEVELS = (0.90, 0.95, 0.99)
FOCUS_CFG = dict(threshold=5.0, min_observations=60, cooldown_ticks=21, return_window=5)


# ---------------------------------------------------------------------------
# Vectorised endpoint BSADF (exact port of psy_bubble._right_tailed_adf, 0 lags)
# ---------------------------------------------------------------------------

def psy_min_window(T: int) -> int:
    """PSY (2015) r0 rule of thumb: floor(T * (0.01 + 1.8/sqrt(T)))."""
    return int(np.floor(T * (0.01 + 1.8 / np.sqrt(T))))


def bsadf_endpoint(window: np.ndarray, min_window: int) -> float:
    """Backward sup ADF statistic at the LAST point of `window` (log prices).

    For every start s with sub-window length len(window)-s >= min_window,
    run the 0-lag ADF regression  dy_i = a + b*y_{i-1} + e  on y[s:], take the
    t-stat on b, return the sup. Vectorised over starts via suffix sums.
    """
    y = np.asarray(window, dtype=np.float64)
    y = y - y.mean()                      # conditioning only; t-stat invariant
    L = y.size
    if L < min_window:
        return float("nan")
    x = y[:-1]                            # lagged level
    z = np.diff(y)                        # dy
    # suffix sums: S*(s) = sum over i >= s
    def suf(a):
        return np.cumsum(a[::-1])[::-1]
    Sx, Sz = suf(x), suf(z)
    Sxx, Szz, Sxz = suf(x * x), suf(z * z), suf(x * z)
    starts = np.arange(0, L - min_window + 1)
    n = (L - 1) - starts                  # observations per sub-window regression
    Sx_, Sz_ = Sx[starts], Sz[starts]
    Sxx_c = Sxx[starts] - Sx_ * Sx_ / n
    Szz_c = Szz[starts] - Sz_ * Sz_ / n
    Sxz_c = Sxz[starts] - Sx_ * Sz_ / n
    with np.errstate(divide="ignore", invalid="ignore"):
        b = Sxz_c / Sxx_c
        rss = Szz_c - b * Sxz_c
        sigma2 = rss / (n - 2)
        sigma2 = np.where(sigma2 <= 0, 1e-10, sigma2)     # psy_bubble._ols floor
        var_b = np.maximum(sigma2 / Sxx_c, 1e-15)         # psy_bubble._ols floor
        t = b / np.sqrt(var_b)
    t = np.where(np.isfinite(t), t, -999.0)
    return float(np.max(t))


def rolling_bsadf(logp: np.ndarray, tail: int, min_window: int) -> np.ndarray:
    """BSADF_t for every t (NaN before tail-1), window = logp[t-tail+1..t]."""
    T = logp.size
    out = np.full(T, np.nan)
    for t in range(tail - 1, T):
        out[t] = bsadf_endpoint(logp[t - tail + 1 : t + 1], min_window)
    return out


def bootstrap_cv(tail: int, min_window: int, n_sim: int, seed: int) -> dict:
    """Finite-sample cv of the endpoint BSADF under the pure-RW null."""
    rng = np.random.RandomState(seed)
    stats = np.empty(n_sim)
    for i in range(n_sim):
        rw = np.cumsum(rng.randn(tail))
        stats[i] = bsadf_endpoint(rw, min_window)
    return {lvl: float(np.percentile(stats, 100 * lvl)) for lvl in SIG_LEVELS}


def cross_check_adf(logp: np.ndarray, tail: int, min_window: int, n_checks: int = 200) -> float:
    """max |vectorised - psy_bubble._right_tailed_adf| over random sub-windows."""
    rng = np.random.RandomState(SEED)
    T = logp.size
    worst = 0.0
    for _ in range(n_checks):
        t = rng.randint(tail - 1, T)
        w = logp[t - tail + 1 : t + 1]
        s = rng.randint(0, tail - min_window + 1)
        ref = _right_tailed_adf(w[s:], max_lags=0)
        # vectorised value for that exact start
        y = w - w.mean()
        x, z = y[:-1], np.diff(y)
        xs, zs = x[s:], z[s:]
        n = xs.size
        Sxx_c = xs @ xs - xs.sum() ** 2 / n
        Szz_c = zs @ zs - zs.sum() ** 2 / n
        Sxz_c = xs @ zs - xs.sum() * zs.sum() / n
        b = Sxz_c / Sxx_c
        sigma2 = max((Szz_c - b * Sxz_c) / (n - 2), 1e-10)
        mine = b / np.sqrt(max(sigma2 / Sxx_c, 1e-15))
        worst = max(worst, abs(mine - ref))
    return worst


# ---------------------------------------------------------------------------
# FOCuS leg
# ---------------------------------------------------------------------------

def focus_triggers(prices: np.ndarray) -> np.ndarray:
    det = FocusDetector(FocusConfig(**FOCUS_CFG))
    trig = np.zeros(prices.size, dtype=bool)
    for i, p in enumerate(prices):
        trig[i] = det.update(float(p))
    return trig


def rolling_any(arr: np.ndarray, window: int) -> np.ndarray:
    """out[t] = any(arr[max(0, t-window+1) .. t])."""
    cs = np.cumsum(arr.astype(int))
    out = np.empty(arr.size, dtype=bool)
    for t in range(arr.size):
        lo = max(0, t - window + 1)
        out[t] = (cs[t] - (cs[lo - 1] if lo > 0 else 0)) > 0
    return out


# ---------------------------------------------------------------------------
# Episodes (descriptive dating)
# ---------------------------------------------------------------------------

def episodes_from_flags(flags: np.ndarray, dates: pd.DatetimeIndex, bsadf: np.ndarray,
                        merge_gap: int = 5, min_len: int = 1) -> list:
    """Contiguous flag runs, merging gaps <= merge_gap trading days."""
    idx = np.flatnonzero(flags)
    if idx.size == 0:
        return []
    runs = []
    start = prev = idx[0]
    for i in idx[1:]:
        if i - prev <= merge_gap + 1:
            prev = i
        else:
            runs.append((start, prev))
            start = prev = i
    runs.append((start, prev))
    out = []
    for a, b in runs:
        if b - a + 1 < min_len:
            continue
        seg = bsadf[a : b + 1]
        out.append({
            "start": str(dates[a].date()), "end": str(dates[b].date()),
            "trading_days": int(b - a + 1),
            "max_bsadf": round(float(np.nanmax(seg)), 3),
        })
    return out


# ---------------------------------------------------------------------------
# Walk-forward Brier evaluation
# ---------------------------------------------------------------------------

def laplace(k: float, n: float) -> float:
    return (k + 1.0) / (n + 2.0)


def run_walkforward(flag: np.ndarray, focus_recent: np.ndarray, Y: np.ndarray,
                    label_ok: np.ndarray, shuffle_seed: int | None = None):
    """One walk-forward pass. Returns dict of pointwise Brier arrays + preds.

    flag/focus_recent/Y/label_ok live on the ANALYSIS frame (index 0..N-1).
    label_ok[t] True iff Y[t] is defined (t + H within range).
    If shuffle_seed is not None, the embargoed Y history is permuted before
    fitting the conditional buckets (G1 control) — base rate uses real Y.
    """
    N = flag.size
    splits = daily_splits(N, H)
    rng = np.random.RandomState(shuffle_seed) if shuffle_seed is not None else None

    rows = []
    for sp in splits:
        o, fe = sp.origin, sp.supervised_feature_end
        if not label_ok[o]:
            continue
        assert_features_at_origin([o], o)
        hist = np.arange(0, fe + 1)
        hist = hist[label_ok[hist]]
        yh = Y[hist]
        yh_fit = rng.permutation(yh) if rng is not None else yh

        p_base = laplace(yh.sum(), yh.size)

        m1 = flag[hist] == flag[o]
        p_m1 = laplace(yh_fit[m1].sum(), m1.sum())

        m2 = m1 & (focus_recent[hist] == focus_recent[o])
        p_m2 = laplace(yh_fit[m2].sum(), m2.sum())

        rows.append((o, int(Y[o]), p_base, p_m1, p_m2, float(flag[o])))

    o_idx = np.array([r[0] for r in rows])
    y = np.array([r[1] for r in rows], dtype=float)
    preds = {name: np.array([r[i] for r in rows])
             for i, name in ((2, "base"), (3, "m1"), (4, "m2"), (5, "persist"))}
    briers = {name: (p - y) ** 2 for name, p in preds.items()}
    return {"origins": o_idx, "y": y, "preds": preds, "briers": briers}


def dm_row(brier_a: np.ndarray, brier_b: np.ndarray) -> dict:
    res = diebold_mariano(brier_a, brier_b, horizon=H, alternative="less")
    return {
        "brier_a": float(np.mean(brier_a)), "brier_b": float(np.mean(brier_b)),
        "ratio": float(np.mean(brier_a) / np.mean(brier_b)),
        "dm_stat": float(res.statistic), "p_one_sided": float(res.p_value),
        "n": int(res.n),
    }


# ---------------------------------------------------------------------------
# Full pipeline for one (tail, sig) configuration
# ---------------------------------------------------------------------------

def build_frame(settle: np.ndarray, dates: pd.DatetimeIndex, tail: int):
    logp = np.log(settle)
    w = psy_min_window(tail)
    t0 = time.time()
    bsadf_full = rolling_bsadf(logp, tail, w)
    cv = bootstrap_cv(tail, w, N_SIM, SEED)
    a0 = tail - 1
    return {
        "min_window": w, "cv": cv,
        "bsadf": bsadf_full[a0:], "dates": dates[a0:], "a0": a0,
        "wall_bsadf_s": time.time() - t0,
    }


def evaluate_config(frame: dict, focus_recent_full: np.ndarray, sig: float):
    """Labels + walk-forward for a given flag significance level."""
    bsadf, a0 = frame["bsadf"], frame["a0"]
    flag = bsadf > frame["cv"][sig]
    N = flag.size
    focus_recent = focus_recent_full[a0:]

    Y = np.zeros(N, dtype=int)
    label_ok = np.zeros(N, dtype=bool)
    fl_cs = np.cumsum(flag.astype(int))
    for t in range(N - H):
        Y[t] = 1 if (fl_cs[t + H] - fl_cs[t]) > 0 else 0
        label_ok[t] = True

    wf = run_walkforward(flag, focus_recent, Y, label_ok)
    return flag, Y, label_ok, wf


def main():
    df = pd.read_parquet(DRIVERS)
    settle = df["eua_settle"].to_numpy(dtype=float)
    dates = df.index
    assert not np.isnan(settle).any()

    results = {"config": {
        "tail": TAIL, "horizon": H, "n_sim": N_SIM, "seed": SEED,
        "focus": FOCUS_CFG, "laplace": "(k+1)/(n+2)",
        "splits": "daily_splits: min_train=1000, step=5, h=21, purge/embargo=21",
        "provenance": "data/moonshot/daily_drivers.parquet::eua_settle (Infra D2, real futures CSV, "
                      f"{len(df)} trading days {dates[0].date()}..{dates[-1].date()})",
    }}

    # ---- G1: exact kernel cross-check vs carbonedge psy_bubble -------------
    logp = np.log(settle)
    w504 = psy_min_window(TAIL)
    xchk = cross_check_adf(logp, TAIL, w504)
    print(f"[G1] ADF kernel cross-check vs psy_bubble._right_tailed_adf: max|diff| = {xchk:.3e}")
    assert xchk < 1e-6, "vectorised ADF does not match reference implementation"
    results["g1_adf_crosscheck_maxdiff"] = xchk

    # ---- FOCuS (online, full series) ---------------------------------------
    trig = focus_triggers(settle)
    focus_recent_full = rolling_any(trig, H)
    print(f"[FOCuS] triggers: {int(trig.sum())} on {trig.size} days "
          f"({[str(d.date()) for d in dates[trig]]})")
    results["focus_triggers"] = [str(d.date()) for d in dates[trig]]

    # ---- primary frame (tail 504) ------------------------------------------
    fr = build_frame(settle, dates, TAIL)
    print(f"[PSY] tail={TAIL} min_window={fr['min_window']} "
          f"cv={{{', '.join(f'{k:.0%}: {v:.3f}' for k, v in fr['cv'].items())}}} "
          f"(bsadf wall {fr['wall_bsadf_s']:.1f}s)")
    results["psy"] = {"min_window": fr["min_window"], "cv": {f"{k:.2f}": v for k, v in fr["cv"].items()}}

    # ---- G1: online spot-check — BSADF from truncated series identical -----
    rng = np.random.RandomState(SEED)
    worst = 0.0
    for t_full in rng.randint(TAIL - 1, len(settle), size=5):
        full_val = rolling_bsadf(logp[: t_full + 1], TAIL, fr["min_window"])[t_full]
        worst = max(worst, abs(full_val - fr["bsadf"][t_full - fr["a0"]]))
    print(f"[G1] online spot-check (truncated-series recompute, 5 draws): max|diff| = {worst:.3e}")
    assert worst == 0.0
    results["g1_online_spotcheck_maxdiff"] = worst

    # ---- primary evaluation @ cv95 ------------------------------------------
    flag, Y, label_ok, wf = evaluate_config(fr, focus_recent_full, 0.95)
    adates = fr["dates"]
    n_flag = int(flag.sum())
    print(f"\n[flags@cv95] {n_flag}/{flag.size} days flagged ({n_flag/flag.size:.1%}); "
          f"label base rate (all defined) = {Y[label_ok].mean():.3f}")

    eps = episodes_from_flags(flag, adates, fr["bsadf"])
    print("[episodes] (gap-merge 5 trading days)")
    for e in eps:
        print(f"    {e['start']} .. {e['end']}  ({e['trading_days']}d, max BSADF {e['max_bsadf']})")
    results["episodes_cv95"] = eps

    oos_dates = adates[wf["origins"]]
    print(f"\n[OOS] {len(wf['y'])} folds, origins {oos_dates[0].date()} .. {oos_dates[-1].date()}, "
          f"OOS outcome rate = {wf['y'].mean():.3f}, flagged-at-origin rate = {wf['preds']['persist'].mean():.3f}")
    assert not any(np.isnan(p).any() for p in wf["preds"].values()), "NaN forecasts"

    # baselines first
    b = wf["briers"]
    print(f"\n[baseline] expanding base rate Brier = {np.mean(b['base']):.4f}")
    print(f"[descr.]   deterministic persistence (p=flag_t) Brier = {np.mean(b['persist']):.4f} (no test)")

    tests = {
        "E6a_m1_vs_base": dm_row(b["m1"], b["base"]),
        "E6b_m2_vs_base": dm_row(b["m2"], b["base"]),
        "E6c_m2_vs_m1": dm_row(b["m2"], b["m1"]),
    }
    for k, v in tests.items():
        print(f"[{k}] Brier {v['brier_a']:.4f} vs {v['brier_b']:.4f} "
              f"(ratio {v['ratio']:.3f}) DM={v['dm_stat']:.2f} p={v['p_one_sided']:.3g} n={v['n']}")

    # calibration (descriptive)
    calib = {}
    for f_val in (0, 1):
        m = wf["preds"]["persist"] == f_val
        if m.sum() > 0:
            calib[f"flag={f_val}"] = {
                "n": int(m.sum()),
                "mean_pred_m1": float(wf["preds"]["m1"][m].mean()),
                "outcome_rate": float(wf["y"][m].mean()),
            }
    print(f"[calibration m1] {calib}")

    # ---- G1 shuffled-label control ------------------------------------------
    wf_sh = run_walkforward(flag, focus_recent_full[fr["a0"]:], Y, label_ok, shuffle_seed=SEED)
    sh = dm_row(wf_sh["briers"]["m1"], wf_sh["briers"]["base"])
    print(f"\n[G1 shuffled-label] m1 Brier {sh['brier_a']:.4f} vs base {sh['brier_b']:.4f} "
          f"(ratio {sh['ratio']:.3f}) p={sh['p_one_sided']:.3g}  -> skill must vanish")
    results["g1_shuffled"] = sh

    # ---- G4 stability: halves + 8-chunk win rate ----------------------------
    d = b["m1"] - b["base"]
    nn = d.size
    halves = {}
    for name, sl in (("H1", slice(0, nn // 2)), ("H2", slice(nn // 2, nn))):
        halves[name] = {
            "skill_pct": float(100 * (1 - np.mean(b["m1"][sl]) / np.mean(b["base"][sl]))),
            "n": int(len(d[sl])),
            "dates": f"{oos_dates[sl][0].date()}..{oos_dates[sl][-1].date()}",
        }
    chunks = np.array_split(d, 8)
    winrate = float(np.mean([np.mean(c) < 0 for c in chunks]))
    print(f"[G4] halves skill%: H1 {halves['H1']['skill_pct']:.1f} | H2 {halves['H2']['skill_pct']:.1f}; "
          f"8-chunk win-rate = {winrate:.2f}")

    # validated-era subset (origins >= 2021-10-18, the CO2.L-cross-validated window
    # from Infra D2/exp002) — sensitivity of E6a, NOT a new BH row
    val_mask = np.asarray(oos_dates >= pd.Timestamp("2021-10-18"))
    if int(val_mask.sum()) >= 30:
        val_sub = dm_row(b["m1"][val_mask], b["base"][val_mask])
    else:
        val_sub = {}
    val_sub["n_folds"] = int(val_mask.sum())
    val_sub["first_origin"] = str(oos_dates[val_mask][0].date()) if val_mask.any() else None
    print(f"[sens validated-era >=2021-10-18] n={val_sub['n_folds']} "
          f"Brier {val_sub.get('brier_a', float('nan')):.4f} vs {val_sub.get('brier_b', float('nan')):.4f} "
          f"p={val_sub.get('p_one_sided', float('nan')):.3g}")
    results["validated_era_subset_E6a"] = val_sub

    results["primary_cv95"] = {
        "n_days": int(flag.size), "n_flagged": n_flag,
        "flag_share": float(n_flag / flag.size),
        "oos_folds": int(len(wf["y"])),
        "oos_start": str(oos_dates[0].date()), "oos_end": str(oos_dates[-1].date()),
        "oos_outcome_rate": float(wf["y"].mean()),
        "brier_base": float(np.mean(b["base"])),
        "brier_persist_descriptive": float(np.mean(b["persist"])),
        "tests": tests, "calibration_m1": calib,
        "g4_halves": halves, "g4_8chunk_winrate": winrate,
    }

    # pointwise per-fold record (for any later subset analysis / BH audit)
    results["pointwise_cv95"] = {
        "origin_dates": [str(d.date()) for d in oos_dates],
        "y": [int(v) for v in wf["y"]],
        "p_base": [round(float(v), 6) for v in wf["preds"]["base"]],
        "p_m1": [round(float(v), 6) for v in wf["preds"]["m1"]],
        "p_m2": [round(float(v), 6) for v in wf["preds"]["m2"]],
        "flag_at_origin": [int(v) for v in wf["preds"]["persist"]],
    }

    # ---- E6d onset leg -------------------------------------------------------
    N = flag.size
    flag_recent = rolling_any(flag, H)          # any flag in last 21d incl. today
    eligible = ~flag_recent
    warn = fr["bsadf"] > fr["cv"][0.90]

    splits = daily_splits(N, H)
    rows = []
    for sp in splits:
        o, fe = sp.origin, sp.supervised_feature_end
        if not label_ok[o] or not eligible[o]:
            continue
        hist = np.arange(0, fe + 1)
        hist = hist[label_ok[hist] & eligible[hist]]
        if hist.size < 30:
            continue
        yh = Y[hist]
        p_base = laplace(yh.sum(), yh.size)
        m = warn[hist] == warn[o]
        p_w = laplace(yh[m].sum(), m.sum())
        rows.append((o, int(Y[o]), p_base, p_w, bool(warn[o])))
    if rows:
        y_on = np.array([r[1] for r in rows], dtype=float)
        pb = np.array([r[2] for r in rows]); pw = np.array([r[3] for r in rows])
        br_b, br_w = (pb - y_on) ** 2, (pw - y_on) ** 2
        onset = dm_row(br_w, br_b)
        onset.update({
            "n_folds": len(rows), "n_onsets_oos": int(y_on.sum()),
            "n_warn_at_origin": int(sum(r[4] for r in rows)),
        })
    else:
        onset = {"n_folds": 0, "p_one_sided": float("nan")}
    print(f"\n[E6d onset] folds={onset.get('n_folds')} onsets_OOS={onset.get('n_onsets_oos')} "
          f"warn@origin={onset.get('n_warn_at_origin')} "
          f"Brier {onset.get('brier_a', float('nan')):.4f} vs base {onset.get('brier_b', float('nan')):.4f} "
          f"p={onset.get('p_one_sided'):.3g}")
    results["E6d_onset"] = onset

    # ---- sensitivities (NOT new BH rows) -------------------------------------
    sens = {}
    for sig in (0.90, 0.99):
        _, _, _, wf_s = evaluate_config(fr, focus_recent_full, sig)
        bs = wf_s["briers"]
        sens[f"cv{int(sig*100)}_tail504"] = dm_row(bs["m1"], bs["base"])
    fr252 = build_frame(settle, dates, 252)
    _, _, _, wf252 = evaluate_config(fr252, focus_recent_full, 0.95)
    b252 = wf252["briers"]
    sens["cv95_tail252"] = dm_row(b252["m1"], b252["base"])
    sens["cv95_tail252"]["min_window"] = fr252["min_window"]
    sens["cv95_tail252"]["cv"] = {f"{k:.2f}": v for k, v in fr252["cv"].items()}
    results["sensitivities_E6a"] = sens
    print("\n[sensitivities E6a: m1 vs base]")
    for k, v in sens.items():
        print(f"    {k}: Brier {v['brier_a']:.4f} vs {v['brier_b']:.4f} "
              f"(ratio {v['ratio']:.3f}) p={v['p_one_sided']:.3g} n={v['n']}")
    results["episodes_cv95_tail252"] = episodes_from_flags(
        fr252["bsadf"] > fr252["cv"][0.95], fr252["dates"], fr252["bsadf"])

    OUT_JSON.write_text(json.dumps(results, indent=1))
    print(f"\nwrote {OUT_JSON}")


if __name__ == "__main__":
    main()
