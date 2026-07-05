"""Exp #2 — E1 auction discount model (WHERE axis flagship).

Target
------
Carry-adjusted auction discount, in PERCENT of the spot-equivalent secondary
price:

    d_t = 100 * (P_auction_t - S*_t) / S*_t
    S*_t = S_t * (1 - r_t * tau_t)          (carry-strip, RESEARCH_INPUTS #E1)

where S_t is the SAME-DAY EUA front-December futures settlement
(data/moonshot/daily_drivers.parquet, real exchange history), r_t the ECB
deposit facility rate known strictly BEFORE the auction day (asof t-1), and
tau_t the year-fraction from the auction date to the front-Dec expiry
(last Monday of December — ICE convention; documented simplification: the
continuous futures series is assumed to roll at that expiry).

Decision-time discipline (CRITICAL)
-----------------------------------
The bid decision happens BEFORE the auction clears (~11:00 CET). Features may
use ONLY:
  * outcomes of auctions on STRICTLY EARLIER dates (panel has zero duplicate
    dates, verified at build time),
  * driver prices of STRICTLY EARLIER days (merge_asof backward with
    allow_exact_matches=False),
  * ex-ante-known auction metadata (announced volume, venue, weekday, carry).
Same-day settlement S_t appears ONLY in the label. Programmatic leakage
asserts enforce all of this at dataset-build time.

Models (spec RESEARCH_INPUTS.md #E1)
------------------------------------
 (a) rolling-20-auction mean of past d   (champion baseline)
 (b) expanding mean of past d
 (c) ridge on {cover-ratio lags, volume, weekday, bid-dispersion lags,
     gas/coal 5d moves, ...}
 (d) LightGBM, same features
 (e) linear quantile regression (statsmodels QuantReg) -> quantiles of d and
     P(d < -0.1%)

Baselines: d = 0 and expanding mean; champion comparator: rolling-20.

Protocol: moonshot/eval.py walk-forward (expanding, purged/embargoed),
min_train=150 auctions, step=1, horizon=1 (next auction). MAE + pinball +
DM (Newey-West HAC + Harvey-Leybourne-Newbold, one-sided) vs d=0 AND vs
rolling-20.

Economic translation (G5-lite): "bid at auction when predicted discount
< -0.1%" vs "always secondary", realized EUR/t on OOS auctions after a
0.05 EUR/t auction access fee.

Data-integrity note (found 2026-07-05 during this experiment)
--------------------------------------------------------------
The futures CSV (`data/raw/carbon_emission_futures_data.csv`) is only
independently validated from 2021-10-18 (CO2.L daily-return corr 0.961,
level anchors Dec-2021 ok). BEFORE ~2021 it runs systematically 5-10%
ABOVE the EEX auction clearing series, contradicts known market history
(claims 27.42 EUR on 2018-09-10 — the 2018 EUA high was 25.79 intraday),
and implies unexploited same-day arbitrages of up to 16% at cover-ratio~2
auctions with 17+ bank bidders — impossible. The pre-validated-era rows are
therefore an UNVERIFIABLE label (iron rule 1): the HEADLINE run uses
--start 2021-10-18; the full-panel run is a flagged sensitivity only.

Run:  python -m moonshot.experiments.exp002_auction_discount
      python -m moonshot.experiments.exp002_auction_discount --start 2021-10-18 --tag validated
Output: moonshot/experiments/exp002_results[_TAG].json + stdout report.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import warnings
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from moonshot.eval import (
    LeakageError,
    diebold_mariano,
    pinball_loss,
    walk_forward_splits,
)

REPO = Path(__file__).resolve().parents[2]
PANEL = REPO / "data/moonshot/auction_panel.parquet"
DRIVERS = REPO / "data/moonshot/daily_drivers.parquet"
OUT_JSON = REPO / "moonshot/experiments/exp002_results.json"
DATASET_OUT = REPO / "data/moonshot/auction_discount_dataset.parquet"

MIN_TRAIN = 150
STEP = 1
HORIZON = 1
SEED = 42
FEE_EUR_T = 0.05          # auction access fee, EUR/t
ECON_THRESHOLD = -0.1     # participate when predicted d < -0.1 (percent)
EVENT_THRESHOLD = -0.1    # P(d < -0.1%) event for the quantile model
TAUS = (0.10, 0.25, 0.50, 0.75, 0.90)
QUANTREG_REFIT_EVERY = 10  # QuantReg is slow; stale-refit uses ONLY older data
LGBM_REFIT_EVERY = 5       # ~0.5 s/fit; stale model = strictly older info (safe)
RIDGE_ALPHA = 1.0
LGBM_PARAMS = dict(
    n_estimators=300,
    learning_rate=0.05,
    num_leaves=15,
    min_child_samples=20,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    random_state=SEED,
    verbosity=-1,
    n_jobs=1,
)


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------


def _front_dec_expiry(d: pd.Timestamp) -> pd.Timestamp:
    """Last Monday of December of the front-December contract year."""
    for year in (d.year, d.year + 1):
        dec31 = date(year, 12, 31)
        exp = dec31 - timedelta(days=dec31.weekday())  # Monday=0
        exp = pd.Timestamp(exp)
        if d <= exp:
            return exp
    raise RuntimeError("unreachable")


def _venue(name: str) -> str:
    if re.search(r"CAP\d[- ]EU", name):
        return "EU"
    if re.search(r"\bDE\b", name) or name.endswith(" DE"):
        return "DE"
    if "PL" in name:
        return "PL"
    return "OTHER"


def build_dataset() -> pd.DataFrame:
    ap = pd.read_parquet(PANEL).sort_values("date").reset_index(drop=True)
    dd = pd.read_parquet(DRIVERS)
    dd.index = pd.to_datetime(dd.index)
    dd = dd.sort_index()
    ap["date"] = pd.to_datetime(ap["date"])

    # zero duplicate auction dates -> index order == strict date order
    if ap["date"].duplicated().any():
        raise LeakageError("duplicate auction dates: same-day embargo broken")
    if not ap["date"].is_monotonic_increasing:
        raise LeakageError("auction panel not date-sorted")

    ap["venue"] = ap["auction_name"].astype(str).map(_venue)

    # ---- LABEL: same-day settlement (exact join; label-only) --------------
    ap = ap.merge(
        dd[["eua_settle"]].rename(columns={"eua_settle": "settle_same_day"}),
        left_on="date",
        right_index=True,
        how="left",
    )
    n_drop = int(ap["settle_same_day"].isna().sum())
    ap = ap.dropna(subset=["settle_same_day"]).reset_index(drop=True)

    # carry strip: r known strictly before the auction day (asof t-1)
    dfr = dd[["ecb_dfr"]].reset_index().rename(columns={"index": "ddate"})
    ap = pd.merge_asof(
        ap,
        dfr,
        left_on="date",
        right_on="ddate",
        direction="backward",
        allow_exact_matches=False,
    ).drop(columns=["ddate"])
    exp_dates = ap["date"].map(_front_dec_expiry)
    ap["tau_dec"] = (exp_dates - ap["date"]).dt.days / 365.0
    ap["r_carry"] = ap["ecb_dfr"] / 100.0
    ap["s_star"] = ap["settle_same_day"] * (1.0 - ap["r_carry"] * ap["tau_dec"])
    ap["d_pct"] = 100.0 * (ap["clearing_price"] - ap["s_star"]) / ap["s_star"]

    # ---- FEATURES: strictly-prior auction outcomes -------------------------
    ap["disp_rel"] = 100.0 * ap["bid_dispersion"] / ap["clearing_price"]
    ap["skew_rel"] = 100.0 * ap["skew"] / ap["clearing_price"]
    for lag in (1, 2, 3):
        ap[f"d_lag{lag}"] = ap["d_pct"].shift(lag)
    ap["d_roll5"] = ap["d_pct"].shift(1).rolling(5, min_periods=5).mean()
    ap["d_roll20"] = ap["d_pct"].shift(1).rolling(20, min_periods=20).mean()
    ap["cover_lag1"] = ap["cover_ratio"].shift(1)
    ap["cover_lag2"] = ap["cover_ratio"].shift(2)
    ap["cover_roll5"] = ap["cover_ratio"].shift(1).rolling(5, min_periods=5).mean()
    ap["disprel_lag1"] = ap["disp_rel"].shift(1)
    ap["disprel_roll5"] = ap["disp_rel"].shift(1).rolling(5, min_periods=5).mean()
    ap["skewrel_lag1"] = ap["skew_rel"].shift(1)
    ap["nbid_lag1"] = ap["n_bidders"].shift(1)
    ap["d_venue_lag1"] = ap.groupby("venue")["d_pct"].shift(1)
    ap["cover_venue_lag1"] = ap.groupby("venue")["cover_ratio"].shift(1)
    ap["days_since_prev"] = (ap["date"] - ap["date"].shift(1)).dt.days

    # ex-ante-known metadata
    ap["log_volume"] = np.log(ap["volume"].astype(float))
    ap["vol_ratio_roll20"] = ap["volume"] / (
        ap["volume"].shift(1).rolling(20, min_periods=20).mean()
    )
    wd = ap["date"].dt.weekday
    for i, nm in enumerate(["tue", "wed", "thu", "fri"], start=1):
        ap[f"wd_{nm}"] = (wd == i).astype(float)
    for v in ("DE", "PL", "OTHER"):
        ap[f"venue_{v}"] = (ap["venue"] == v).astype(float)
    ap["r_times_tau"] = 100.0 * ap["r_carry"] * ap["tau_dec"]

    # ---- FEATURES: driver prices, strictly-prior day (asof, no exact) ------
    drv = dd.copy()
    drv["eua_ret_1d"] = np.log(drv["eua_settle"] / drv["eua_settle"].shift(1)) * 100
    drv["eua_ret_5d"] = np.log(drv["eua_settle"] / drv["eua_settle"].shift(5)) * 100
    drv["eua_vol20"] = drv["eua_logret"].rolling(20, min_periods=20).std() * 100
    drv["gas_ret_5d"] = np.log(drv["ttf_gas_close"] / drv["ttf_gas_close"].shift(5)) * 100
    drv["coal_ret_5d"] = np.log(drv["coal_api2_close"] / drv["coal_api2_close"].shift(5)) * 100
    drv_feat = (
        drv[["eua_ret_1d", "eua_ret_5d", "eua_vol20", "gas_ret_5d", "coal_ret_5d"]]
        .reset_index()
        .rename(columns={"index": "drv_date"})
    )
    ap = pd.merge_asof(
        ap,
        drv_feat,
        left_on="date",
        right_on="drv_date",
        direction="backward",
        allow_exact_matches=False,
    )

    # ---- programmatic leakage asserts --------------------------------------
    if not (ap["drv_date"] < ap["date"]).all():
        raise LeakageError("driver feature date >= auction date")
    # shifted-lag construction guarantee: previous row is strictly earlier
    if not (ap["date"].shift(1).dropna() < ap["date"].iloc[1:]).all():
        raise LeakageError("lag features draw on non-prior auctions")
    if ap["d_pct"].isna().any():
        raise LeakageError("NaN target after join")

    ap = ap.drop(columns=["drv_date"])
    ap.attrs["n_dropped_no_settle"] = n_drop
    return ap


FEATURES = [
    "d_lag1", "d_lag2", "d_lag3", "d_roll5", "d_roll20",
    "cover_lag1", "cover_lag2", "cover_roll5",
    "disprel_lag1", "disprel_roll5", "skewrel_lag1", "nbid_lag1",
    "d_venue_lag1", "cover_venue_lag1", "days_since_prev",
    "log_volume", "vol_ratio_roll20",
    "wd_tue", "wd_wed", "wd_thu", "wd_fri",
    "venue_DE", "venue_PL", "venue_OTHER",
    "tau_dec", "r_times_tau",
    "eua_ret_1d", "eua_ret_5d", "eua_vol20", "gas_ret_5d", "coal_ret_5d",
]


# ---------------------------------------------------------------------------
# Models (walk-forward, refit per fold unless noted)
# ---------------------------------------------------------------------------


def run_baselines(y: np.ndarray, splits) -> dict:
    zero = np.zeros(len(splits))
    expm = np.empty(len(splits))
    r20 = np.empty(len(splits))
    for k, sp in enumerate(splits):
        hist = y[: sp.origin + 1]
        expm[k] = hist.mean()
        r20[k] = hist[-20:].mean()
    return {"zero": zero, "expanding": expm, "roll20": r20}


def run_ridge(X: np.ndarray, y: np.ndarray, splits, alpha: float = RIDGE_ALPHA,
              shuffle_seed: int | None = None, fold_subsample: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Returns (preds, test_positions). Median-impute + standardize fit on the
    training fold only. shuffle_seed permutes TRAIN labels (G1 check)."""
    from sklearn.linear_model import Ridge

    preds, pos = [], []
    rng = np.random.default_rng(shuffle_seed)
    for k, sp in enumerate(splits):
        if k % fold_subsample:
            continue
        Xtr, ytr = X[: sp.origin + 1], y[: sp.origin + 1].copy()
        if shuffle_seed is not None:
            rng.shuffle(ytr)
        med = np.nanmedian(Xtr, axis=0)
        med = np.where(np.isnan(med), 0.0, med)
        Xtr_i = np.where(np.isnan(Xtr), med, Xtr)
        mu, sd = Xtr_i.mean(axis=0), Xtr_i.std(axis=0)
        sd[sd == 0] = 1.0
        xt = np.where(np.isnan(X[sp.test_index]), med, X[sp.test_index])
        model = Ridge(alpha=alpha)
        model.fit((Xtr_i - mu) / sd, ytr)
        preds.append(float(model.predict(((xt - mu) / sd)[None, :])[0]))
        pos.append(k)
    return np.array(preds), np.array(pos)


def run_lgbm(X: np.ndarray, y: np.ndarray, splits, params: dict = LGBM_PARAMS,
             shuffle_seed: int | None = None, fold_subsample: int = 1,
             refit_every: int = LGBM_REFIT_EVERY) -> tuple[np.ndarray, np.ndarray]:
    """Refit every `refit_every` evaluated folds; between refits the LAST
    fitted model predicts (trained on strictly OLDER data -> no leakage,
    slightly conservative). Shuffle runs (G1) refit at every evaluated fold."""
    from lightgbm import LGBMRegressor

    preds, pos = [], []
    rng = np.random.default_rng(shuffle_seed)
    model = None
    n_eval = -1
    for k, sp in enumerate(splits):
        if k % fold_subsample:
            continue
        n_eval += 1
        if model is None or n_eval % refit_every == 0 or shuffle_seed is not None:
            ytr = y[: sp.origin + 1].copy()
            if shuffle_seed is not None:
                rng.shuffle(ytr)
            model = LGBMRegressor(**params)
            model.fit(X[: sp.origin + 1], ytr)
        preds.append(float(model.predict(X[sp.test_index][None, :])[0]))
        pos.append(k)
    return np.array(preds), np.array(pos)


def run_quantreg(X: np.ndarray, y: np.ndarray, splits,
                 taus=TAUS, refit_every: int = QUANTREG_REFIT_EVERY) -> np.ndarray:
    """Linear quantile regression. Refit every `refit_every` folds; between
    refits the LAST fitted model predicts (uses only OLDER data -> safe).
    Returns (n_folds, n_taus) predicted quantiles (monotone-sorted)."""
    import statsmodels.api as sm

    out = np.empty((len(splits), len(taus)))
    fitted = None  # list of (params per tau), plus imputation median
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for k, sp in enumerate(splits):
            if fitted is None or k % refit_every == 0:
                Xtr, ytr = X[: sp.origin + 1], y[: sp.origin + 1]
                med = np.nanmedian(Xtr, axis=0)
                med = np.where(np.isnan(med), 0.0, med)
                Xtr_i = np.where(np.isnan(Xtr), med, Xtr)
                mu, sd = Xtr_i.mean(axis=0), Xtr_i.std(axis=0)
                sd[sd == 0] = 1.0
                Ztr = sm.add_constant((Xtr_i - mu) / sd, has_constant="add")
                params = []
                for tau in taus:
                    res = sm.QuantReg(ytr, Ztr).fit(q=tau, max_iter=500)
                    params.append(np.asarray(res.params))
                fitted = (params, med, mu, sd)
            params, med, mu, sd = fitted
            xt = np.where(np.isnan(X[sp.test_index]), med, X[sp.test_index])
            zt = np.concatenate([[1.0], (xt - mu) / sd])
            out[k] = np.sort([float(zt @ p) for p in params])
    return out


def empirical_quantile_baselines(y: np.ndarray, splits, taus=TAUS):
    """Unconditional empirical quantiles of past d: expanding and rolling-20."""
    exp_q = np.empty((len(splits), len(taus)))
    r20_q = np.empty((len(splits), len(taus)))
    for k, sp in enumerate(splits):
        hist = y[: sp.origin + 1]
        exp_q[k] = np.quantile(hist, taus)
        r20_q[k] = np.quantile(hist[-20:], taus)
    return exp_q, r20_q


def prob_below(quantiles: np.ndarray, taus, threshold: float) -> np.ndarray:
    """P(d < threshold) by linear interpolation of the predicted quantile
    function (clipped to [0.01, 0.99] outside the tau range)."""
    taus = np.asarray(taus, dtype=float)
    out = np.empty(quantiles.shape[0])
    for i, q in enumerate(quantiles):
        out[i] = float(np.clip(np.interp(threshold, q, taus,
                                         left=0.01, right=0.99), 0.01, 0.99))
    return out


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------


def mae_and_dm(y_test, preds, base_zero, base_r20):
    err = np.abs(y_test - preds)
    dm_zero = diebold_mariano(err, np.abs(y_test - base_zero),
                              horizon=1, alternative="less")
    dm_r20 = diebold_mariano(err, np.abs(y_test - base_r20),
                             horizon=1, alternative="less")
    return {
        "mae": float(err.mean()),
        "dm_vs_zero": {"stat": dm_zero.statistic, "p": dm_zero.p_value},
        "dm_vs_roll20": {"stat": dm_r20.statistic, "p": dm_r20.p_value},
    }


def economics(y_test, s_star_test, participate: np.ndarray) -> dict:
    """Realized EUR/t of 'bid at auction where participate else secondary'
    vs always-secondary (=0 by construction). Savings per participated
    auction = (S* - P_auction) - fee = -d/100 * S* - fee."""
    sav_if_bid = (-y_test / 100.0) * s_star_test - FEE_EUR_T
    sav = np.where(participate, sav_if_bid, 0.0)
    n_part = int(participate.sum())
    res = {
        "n_oos": int(len(y_test)),
        "n_participations": n_part,
        "participation_rate": float(participate.mean()),
        "total_eur_per_t_sum": float(sav.sum()),
        "mean_eur_t_all_auctions": float(sav.mean()),
        "mean_eur_t_per_participation": float(sav[participate].mean()) if n_part else 0.0,
        "win_rate_participations": float((sav[participate] > 0).mean()) if n_part else 0.0,
    }
    return res


def half_stability(dates_test, y_test, preds, base):
    mid = dates_test[len(dates_test) // 2]
    first = dates_test < mid
    out = {}
    for name, mask in (("H1", first), ("H2", ~first)):
        mae_m = float(np.abs(y_test[mask] - preds[mask]).mean())
        mae_b = float(np.abs(y_test[mask] - base[mask]).mean())
        out[name] = {"mae_model": mae_m, "mae_base": mae_b,
                     "skill_pct": 100.0 * (1 - mae_m / mae_b)}
    return out


def rolling_winrate(y_test, preds, base, n_chunks: int = 8) -> float:
    idx = np.array_split(np.arange(len(y_test)), n_chunks)
    wins = 0
    for ii in idx:
        if np.abs(y_test[ii] - preds[ii]).mean() < np.abs(y_test[ii] - base[ii]).mean():
            wins += 1
    return wins / n_chunks


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default=None,
                        help="drop auctions before this date (era filter, "
                             "e.g. 2021-10-18 = CO2.L-validated futures era)")
    parser.add_argument("--tag", default="",
                        help="suffix for the results JSON filename")
    args = parser.parse_args()
    out_json = (OUT_JSON if not args.tag else
                OUT_JSON.with_name(f"exp002_results_{args.tag}.json"))

    warnings.filterwarnings("ignore")  # all-NaN medians pre-2017-10 gas etc.
    t0 = time.time()
    df = build_dataset()
    df.to_parquet(DATASET_OUT)
    if args.start:
        # era filter AFTER feature construction: features of the first kept
        # rows may draw on earlier (dropped) auctions — that is fine, they
        # were known at decision time; only the LABEL era is restricted.
        df = df[df["date"] >= pd.Timestamp(args.start)].reset_index(drop=True)
    n = len(df)
    y = df["d_pct"].to_numpy()
    X = df[FEATURES].to_numpy(dtype=float)
    dates = df["date"].to_numpy()
    s_star = df["s_star"].to_numpy()

    splits = list(walk_forward_splits(n, min_train=MIN_TRAIN, step=STEP,
                                      horizon=HORIZON))
    test_idx = np.array([sp.test_index for sp in splits])
    y_test = y[test_idx]
    s_star_test = s_star[test_idx]
    dates_test = dates[test_idx]

    print(f"dataset: {n} auctions {pd.Timestamp(dates[0]).date()} .. "
          f"{pd.Timestamp(dates[-1]).date()}  |  OOS folds: {len(splits)} "
          f"({pd.Timestamp(dates_test[0]).date()} .. {pd.Timestamp(dates_test[-1]).date()})")
    print(f"target d_pct: mean {y.mean():+.3f}%  sd {y.std():.3f}%  "
          f"share d<0: {(y < 0).mean():.3f}  dropped(no settle): "
          f"{df.attrs['n_dropped_no_settle']}")

    results = {"meta": {
        "era_start_filter": args.start, "tag": args.tag,
        "n_auctions": n, "n_oos": len(splits), "min_train": MIN_TRAIN,
        "step": STEP, "horizon": HORIZON, "seed": SEED,
        "fee_eur_t": FEE_EUR_T, "econ_threshold_pct": ECON_THRESHOLD,
        "taus": list(TAUS), "features": FEATURES,
        "oos_start": str(pd.Timestamp(dates_test[0]).date()),
        "oos_end": str(pd.Timestamp(dates_test[-1]).date()),
        "target_mean_pct": float(y.mean()), "target_share_neg": float((y < 0).mean()),
    }}

    # ---- baselines (a, b + zero) -------------------------------------------
    base = run_baselines(y, splits)
    for name in ("zero", "expanding", "roll20"):
        m = mae_and_dm(y_test, base[name], base["zero"], base["roll20"])
        m["half_stability_vs_roll20"] = half_stability(dates_test, y_test,
                                                       base[name], base["roll20"])
        results[name] = m
        print(f"[{name:9s}] MAE {m['mae']:.4f}  p(vs 0) {m['dm_vs_zero']['p']:.2e}  "
              f"p(vs r20) {m['dm_vs_roll20']['p']:.3f}")

    # ---- (c) ridge ----------------------------------------------------------
    t = time.time()
    ridge_pred, _ = run_ridge(X, y, splits)
    m = mae_and_dm(y_test, ridge_pred, base["zero"], base["roll20"])
    m["half_stability_vs_roll20"] = half_stability(dates_test, y_test, ridge_pred, base["roll20"])
    m["rolling_winrate_vs_roll20"] = rolling_winrate(y_test, ridge_pred, base["roll20"])
    m["alpha_sensitivity"] = {}  # MAE + skill-vs-roll20 sign per alpha step
    for a in (0.3, 3.0):
        p_a, _ = run_ridge(X, y, splits, alpha=a)
        mae_a = float(np.abs(y_test - p_a).mean())
        m["alpha_sensitivity"][a] = {
            "mae": mae_a, "skill_vs_roll20_pct": 100.0 * (1 - mae_a / results["roll20"]["mae"])}
    m["wall_s"] = round(time.time() - t, 1)
    results["ridge"] = m
    print(f"[ridge    ] MAE {m['mae']:.4f}  p(vs 0) {m['dm_vs_zero']['p']:.2e}  "
          f"p(vs r20) {m['dm_vs_roll20']['p']:.3f}  ({m['wall_s']}s)")

    # ---- (d) LightGBM --------------------------------------------------------
    t = time.time()
    lgbm_pred, _ = run_lgbm(X, y, splits)
    m = mae_and_dm(y_test, lgbm_pred, base["zero"], base["roll20"])
    m["half_stability_vs_roll20"] = half_stability(dates_test, y_test, lgbm_pred, base["roll20"])
    m["rolling_winrate_vs_roll20"] = rolling_winrate(y_test, lgbm_pred, base["roll20"])
    m["leaves_sensitivity"] = {}  # every-3rd-fold, matched-fold roll20 compare
    for lv in (7, 31):
        params = dict(LGBM_PARAMS, num_leaves=lv)
        p_l, pos_l = run_lgbm(X, y, splits, params=params, fold_subsample=3)
        mae_l = float(np.abs(y_test[pos_l] - p_l).mean())
        mae_b = float(np.abs(y_test[pos_l] - base["roll20"][pos_l]).mean())
        m["leaves_sensitivity"][lv] = {
            "mae": mae_l, "skill_vs_roll20_pct": 100.0 * (1 - mae_l / mae_b),
            "n_folds": int(len(pos_l))}
    m["wall_s"] = round(time.time() - t, 1)
    results["lgbm"] = m
    print(f"[lgbm     ] MAE {m['mae']:.4f}  p(vs 0) {m['dm_vs_zero']['p']:.2e}  "
          f"p(vs r20) {m['dm_vs_roll20']['p']:.3f}  ({m['wall_s']}s)")

    # ---- (e) quantile regression ---------------------------------------------
    t = time.time()
    q_pred = run_quantreg(X, y, splits)
    exp_q, r20_q = empirical_quantile_baselines(y, splits)

    def avg_pinball_pointwise(qmat):
        losses = np.column_stack([
            pinball_loss(y_test, qmat[:, j], tau, pointwise=True)
            for j, tau in enumerate(TAUS)
        ])
        return losses.mean(axis=1)

    pl_model = avg_pinball_pointwise(q_pred)
    pl_exp = avg_pinball_pointwise(exp_q)
    pl_r20 = avg_pinball_pointwise(r20_q)
    dm_q_exp = diebold_mariano(pl_model, pl_exp, horizon=1, alternative="less")
    dm_q_r20 = diebold_mariano(pl_model, pl_r20, horizon=1, alternative="less")

    # event P(d < -0.1%): Brier vs expanding base rate
    p_event = prob_below(q_pred, TAUS, EVENT_THRESHOLD)
    event = (y_test < EVENT_THRESHOLD).astype(float)
    base_rate = np.array([
        (y[: sp.origin + 1] < EVENT_THRESHOLD).mean() for sp in splits
    ])
    brier_model = float(((p_event - event) ** 2).mean())
    brier_base = float(((base_rate - event) ** 2).mean())
    dm_brier = diebold_mariano((p_event - event) ** 2, (base_rate - event) ** 2,
                               horizon=1, alternative="less")
    results["quantreg"] = {
        "avg_pinball": float(pl_model.mean()),
        "avg_pinball_expanding_q": float(pl_exp.mean()),
        "avg_pinball_roll20_q": float(pl_r20.mean()),
        "dm_vs_expanding_q": {"stat": dm_q_exp.statistic, "p": dm_q_exp.p_value},
        "dm_vs_roll20_q": {"stat": dm_q_r20.statistic, "p": dm_q_r20.p_value},
        "median_mae": float(np.abs(y_test - q_pred[:, TAUS.index(0.50)]).mean()),
        "event_threshold_pct": EVENT_THRESHOLD,
        "brier_model": brier_model,
        "brier_base_rate": brier_base,
        "dm_brier_vs_base": {"stat": dm_brier.statistic, "p": dm_brier.p_value},
        "refit_every": QUANTREG_REFIT_EVERY,
        "wall_s": round(time.time() - t, 1),
    }
    print(f"[quantreg ] pinball {pl_model.mean():.4f} vs exp-q {pl_exp.mean():.4f} "
          f"(p {dm_q_exp.p_value:.3f}) vs r20-q {pl_r20.mean():.4f} "
          f"(p {dm_q_r20.p_value:.3f})  Brier {brier_model:.4f} vs base "
          f"{brier_base:.4f} (p {dm_brier.p_value:.3f})")

    # ---- G1: shuffled-target check (ridge + lgbm, every 10th fold) -----------
    t = time.time()
    sh_r, pos_r = run_ridge(X, y, splits, shuffle_seed=SEED, fold_subsample=10)
    sh_l, pos_l = run_lgbm(X, y, splits, shuffle_seed=SEED, fold_subsample=10)
    yt_s, z_s, r20_s = y_test[pos_r], base["zero"][pos_r], base["roll20"][pos_r]
    results["shuffled_target"] = {
        "ridge_mae": float(np.abs(yt_s - sh_r).mean()),
        "lgbm_mae": float(np.abs(yt_s - sh_l).mean()),
        "zero_mae_same_folds": float(np.abs(yt_s - z_s).mean()),
        "roll20_mae_same_folds": float(np.abs(yt_s - r20_s).mean()),
        "n_folds": int(len(pos_r)),
        "wall_s": round(time.time() - t, 1),
    }
    st = results["shuffled_target"]
    print(f"[G1 shuffle] ridge {st['ridge_mae']:.4f} lgbm {st['lgbm_mae']:.4f} "
          f"vs zero {st['zero_mae_same_folds']:.4f} roll20 "
          f"{st['roll20_mae_same_folds']:.4f} (skill must vanish)")

    # ---- G5-lite economics ----------------------------------------------------
    econ = {"always_auction": economics(y_test, s_star_test,
                                        np.ones(len(y_test), dtype=bool))}
    strat_preds = {
        "expanding": base["expanding"], "roll20": base["roll20"],
        "ridge": ridge_pred, "lgbm": lgbm_pred,
        "quantreg_median": q_pred[:, TAUS.index(0.50)],
    }
    for name, pr in strat_preds.items():
        econ[f"rule_{name}"] = economics(y_test, s_star_test, pr < ECON_THRESHOLD)
    # HAC significance of selective rules vs always-auction (per-auction savings)
    sav_all = (-y_test / 100.0) * s_star_test - FEE_EUR_T
    for name, pr in strat_preds.items():
        sav_rule = np.where(pr < ECON_THRESHOLD, sav_all, 0.0)
        dm_e = diebold_mariano(-sav_rule, -sav_all, horizon=1, alternative="less")
        econ[f"rule_{name}"]["dm_vs_always_auction"] = {
            "stat": dm_e.statistic, "p": dm_e.p_value}
    results["economics"] = econ
    print("[economics] EUR/t saved vs always-secondary (mean over ALL OOS auctions):")
    for k, v in econ.items():
        extra = (f"  p(vs always-auction) {v['dm_vs_always_auction']['p']:.3f}"
                 if "dm_vs_always_auction" in v else "")
        print(f"  {k:22s} part {v['participation_rate']:.2f}  "
              f"mean {v['mean_eur_t_all_auctions']:+.4f}  "
              f"per-part {v['mean_eur_t_per_participation']:+.4f}  "
              f"win {v['win_rate_participations']:.2f}{extra}")

    results["meta"]["wall_time_s"] = round(time.time() - t0, 1)
    out_json.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {out_json}  (total {results['meta']['wall_time_s']}s)")


if __name__ == "__main__":
    main()
