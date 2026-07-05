"""Skeptic V-E1 — adversarial replication of Exp #2 (auction discount, E1).

Independent code path (does NOT call exp002_auction_discount.build_dataset):
rebuilds the label from the RAW parquets (auction_panel + daily_drivers) with
freshly written expiry/carry/join logic, re-runs the headline walk-forward
eval, and attacks four specific fronts:

(a) TARGET vs DECISION settlement timing — the label uses SAME-DAY EOD settle;
    every feature and the roll20 signal must use strictly-prior info (bids
    close ~11:00 CET before clearing). Independently re-verified via re-joins.
(b) Join alignment auction-date vs settle-date (weekends/holidays audit of
    the dropped rows and the prior-day merge gaps).
(c) Regime stability: DM of roll20 vs zero scored ONLY on 2023+, 2024+, 2025+
    and per calendar year; outlier-trim robustness.
(d) Economics under conservative assumptions: fee grid x {same-day, prior-day}
    secondary execution x carry-spread stress (DFR + 50/100 bp), signal held
    fixed at the pre-registered roll20 < -0.1% rule.

Run:  python -m moonshot.experiments.exp002_skeptic
Out:  moonshot/experiments/exp002_skeptic.json + stdout report.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

from moonshot.eval import diebold_mariano

REPO = Path(__file__).resolve().parents[2]
PANEL = REPO / "data/moonshot/auction_panel.parquet"
DRIVERS = REPO / "data/moonshot/daily_drivers.parquet"
LANDED_DATASET = REPO / "data/moonshot/auction_discount_dataset.parquet"
LANDED_VALIDATED = REPO / "moonshot/experiments/exp002_results_validated.json"
LANDED_ECON = REPO / "moonshot/experiments/exp002_econ_priorday.json"
OUT = REPO / "moonshot/experiments/exp002_skeptic.json"

ERA_START = pd.Timestamp("2021-10-18")
MIN_TRAIN = 150
THRESHOLD = -0.1  # percent, pre-registered participation rule


# --------------------------------------------------------------------------
# Independent label reconstruction (fresh implementation)
# --------------------------------------------------------------------------

def last_monday_of_december(year: int) -> pd.Timestamp:
    d31 = date(year, 12, 31)
    return pd.Timestamp(d31 - timedelta(days=d31.weekday()))


def front_dec_expiry_independent(ts: pd.Timestamp) -> pd.Timestamp:
    exp = last_monday_of_december(ts.year)
    return exp if ts <= exp else last_monday_of_december(ts.year + 1)


def rebuild() -> tuple[pd.DataFrame, dict]:
    ap = pd.read_parquet(PANEL).sort_values("date").reset_index(drop=True)
    ap["date"] = pd.to_datetime(ap["date"])
    dd = pd.read_parquet(DRIVERS)
    dd.index = pd.to_datetime(dd.index)
    dd = dd.sort_index()

    audit: dict = {}

    # (b) join audit BEFORE dropping: which auction dates lack a same-day settle?
    settle = dd["eua_settle"]
    has_settle = ap["date"].isin(settle.index)
    dropped = ap.loc[~has_settle, "date"]
    audit["n_dropped_no_same_day_settle"] = int((~has_settle).sum())
    audit["dropped_dates"] = [str(d.date()) for d in dropped]
    audit["dropped_weekday_counts"] = (
        dropped.dt.day_name().value_counts().to_dict()
    )
    audit["auction_weekday_counts"] = ap["date"].dt.day_name().value_counts().to_dict()
    audit["n_weekend_auctions"] = int((ap["date"].dt.weekday >= 5).sum())

    ap = ap[has_settle].reset_index(drop=True)
    ap["settle_same_day"] = ap["date"].map(settle)

    # duplicate-date check (validated era) — the roll20 signal is leak-free
    # only if consecutive auctions sit on strictly different dates
    era = ap[ap["date"] >= ERA_START]
    audit["n_duplicate_dates_validated_era"] = int(era["date"].duplicated().sum())
    audit["n_duplicate_dates_full"] = int(ap["date"].duplicated().sum())

    # DFR strictly before the auction date (independent asof)
    dfr = dd["ecb_dfr"].dropna()
    dfr_dates = dfr.index.to_numpy()
    pos = np.searchsorted(dfr_dates, ap["date"].to_numpy(), side="left") - 1
    if (pos < 0).any():
        raise AssertionError("auction before first DFR obs")
    ap["r_carry"] = dfr.to_numpy()[pos] / 100.0
    ap["dfr_date"] = dfr_dates[pos]
    if not (ap["dfr_date"] < ap["date"]).all():
        raise AssertionError("DFR not strictly prior to auction date")

    exp_dates = ap["date"].map(front_dec_expiry_independent)
    ap["tau_dec"] = (exp_dates - ap["date"]).dt.days / 365.0
    ap["s_star"] = ap["settle_same_day"] * (1.0 - ap["r_carry"] * ap["tau_dec"])
    ap["d_pct"] = 100.0 * (ap["clearing_price"] - ap["s_star"]) / ap["s_star"]

    # prior-day settle (independent) + carry from prev date
    set_dates = settle.index.to_numpy()
    ppos = np.searchsorted(set_dates, ap["date"].to_numpy(), side="left") - 1
    if (ppos < 0).any():
        raise AssertionError("auction before first settle obs")
    ap["prev_date"] = set_dates[ppos]
    ap["settle_prev"] = settle.to_numpy()[ppos]
    if not (ap["prev_date"] < ap["date"]).all():
        raise AssertionError("prior-day settle not strictly prior")
    gap_days = (ap["date"] - ap["prev_date"]).dt.days
    audit["prev_gap_days_counts"] = gap_days.value_counts().sort_index().to_dict()
    tau_prev = ap["tau_dec"] + gap_days / 365.0
    ap["s_star_prev"] = ap["settle_prev"] * (1.0 - ap["r_carry"] * tau_prev)
    ap["tau_prev"] = tau_prev
    ap["gap_days"] = gap_days

    # (a) driver-feature timing re-verified independently against the landed
    # dataset: eua_ret_1d attached to each auction must equal the log-return
    # ending on a settle date STRICTLY BEFORE the auction date.
    landed = pd.read_parquet(LANDED_DATASET)
    landed["date"] = pd.to_datetime(landed["date"])
    lr = np.log(settle / settle.shift(1)) * 100.0
    prev_ret = lr.to_numpy()[ppos]  # return ending at prev trading day
    merged = ap.merge(landed[["date", "auction_name", "eua_ret_1d", "d_pct",
                              "s_star"]],
                      on=["date", "auction_name"], suffixes=("", "_landed"))
    ok = np.isfinite(merged["eua_ret_1d"].to_numpy())
    audit["feat_eua_ret_1d_max_absdiff_vs_prior_day_return"] = float(
        np.nanmax(np.abs(merged.loc[ok, "eua_ret_1d"].to_numpy()
                         - prev_ret[merged.index.to_numpy()][ok]))
    )
    audit["label_d_pct_max_absdiff_vs_landed"] = float(
        np.abs(merged["d_pct"] - merged["d_pct_landed"]).max())
    audit["s_star_max_absdiff_vs_landed"] = float(
        np.abs(merged["s_star"] - merged["s_star_landed"]).max())
    audit["n_rows_compared_vs_landed"] = int(len(merged))
    audit["n_rows_landed"] = int(len(landed))
    return ap, audit


# --------------------------------------------------------------------------
# Hand-rolled NW-HAC + HLN one-sided DM (cross-check of moonshot.eval)
# --------------------------------------------------------------------------

def dm_by_hand(la: np.ndarray, lb: np.ndarray) -> tuple[float, float]:
    d = np.asarray(la, float) - np.asarray(lb, float)
    T = d.size
    dd = d - d.mean()
    lrv = float(dd @ dd) / T  # h=1 -> lag 0 only
    se = math.sqrt(lrv / T)
    stat = d.mean() / se
    stat *= math.sqrt((T + 1 - 2 + 0) / T)  # HLN, h=1
    return stat, float(sstats.t.cdf(stat, T - 1))


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> None:
    ap, audit = rebuild()
    df = ap[ap["date"] >= ERA_START].reset_index(drop=True)
    n = len(df)
    y = df["d_pct"].to_numpy()
    dates = df["date"].to_numpy()

    # independent walk-forward: origins 149..n-2, test = origin+1
    origins = np.arange(MIN_TRAIN - 1, n - 1)
    test_idx = origins + 1
    y_test = y[test_idx]
    dates_test = dates[test_idx]
    r20 = np.array([y[max(0, o - 19): o + 1].mean() for o in origins])
    expm = np.array([y[: o + 1].mean() for o in origins])
    zero = np.zeros(len(origins))

    res: dict = {"audit": audit, "meta": {
        "n_auctions_era": n, "n_oos": int(len(origins)),
        "oos_start": str(pd.Timestamp(dates_test[0]).date()),
        "oos_end": str(pd.Timestamp(dates_test[-1]).date()),
    }}

    err = {"zero": np.abs(y_test - zero), "expanding": np.abs(y_test - expm),
           "roll20": np.abs(y_test - r20)}
    dm = diebold_mariano(err["roll20"], err["zero"], horizon=1, alternative="less")
    hand_stat, hand_p = dm_by_hand(err["roll20"], err["zero"])
    landed = json.loads(LANDED_VALIDATED.read_text())
    res["headline_replication"] = {
        "mae_zero": float(err["zero"].mean()),
        "mae_expanding": float(err["expanding"].mean()),
        "mae_roll20": float(err["roll20"].mean()),
        "dm_roll20_vs_zero_p_module": dm.p_value,
        "dm_roll20_vs_zero_p_by_hand": hand_p,
        "dm_stat_by_hand": hand_stat,
        "landed_mae_roll20": landed["roll20"]["mae"],
        "landed_p": landed["roll20"]["dm_vs_zero"]["p"],
        "mae_roll20_absdiff_vs_landed": abs(float(err["roll20"].mean())
                                            - landed["roll20"]["mae"]),
    }
    print(f"[headline] zero {err['zero'].mean():.4f}  roll20 "
          f"{err['roll20'].mean():.4f}  p(module) {dm.p_value:.2e}  "
          f"p(hand) {hand_p:.2e}  landed p {landed['roll20']['dm_vs_zero']['p']:.2e}")

    # ---- (c) regime-stability subsets -----------------------------------
    subsets = {"2023+": dates_test >= np.datetime64("2023-01-01"),
               "2024+": dates_test >= np.datetime64("2024-01-01"),
               "2025+": dates_test >= np.datetime64("2025-01-01")}
    for yr in (2022, 2023, 2024, 2025, 2026):
        m = ((dates_test >= np.datetime64(f"{yr}-01-01"))
             & (dates_test < np.datetime64(f"{yr + 1}-01-01")))
        subsets[str(yr)] = m
    res["subsets_roll20_vs_zero"] = {}
    for name, m in subsets.items():
        if m.sum() < 30:
            continue
        d = diebold_mariano(err["roll20"][m], err["zero"][m], horizon=1,
                            alternative="less")
        mz, mr = float(err["zero"][m].mean()), float(err["roll20"][m].mean())
        res["subsets_roll20_vs_zero"][name] = {
            "n": int(m.sum()), "mae_zero": mz, "mae_roll20": mr,
            "skill_pct": 100.0 * (1 - mr / mz), "p_one_sided": d.p_value}
        print(f"[subset {name:5s}] n {m.sum():4d}  zero {mz:.4f}  "
              f"roll20 {mr:.4f}  skill {100 * (1 - mr / mz):+5.1f}%  "
              f"p {d.p_value:.3g}")

    # outlier-trim: drop the k largest |loss-diff| folds
    ld = err["roll20"] - err["zero"]
    res["outlier_trim"] = {"fold_winrate_roll20": float((ld < 0).mean())}
    for k in (5, 10, 20):
        keep = np.argsort(-np.abs(ld))[k:]
        d = diebold_mariano(err["roll20"][keep], err["zero"][keep], horizon=1,
                            alternative="less")
        res["outlier_trim"][f"drop_top{k}"] = {
            "skill_pct": 100.0 * (1 - err["roll20"][keep].mean()
                                  / err["zero"][keep].mean()),
            "p_one_sided": d.p_value}
        print(f"[trim top{k:2d}] skill "
              f"{res['outlier_trim'][f'drop_top{k}']['skill_pct']:+5.1f}%  "
              f"p {d.p_value:.3g}")

    # per-venue MAE (heterogeneity probe, no test)
    venues = df["auction_name"].astype(str).str.extract(
        r"(CAP\d[- ]EU|DE|PL)", expand=False).fillna("OTHER").to_numpy()[test_idx]
    res["per_venue"] = {}
    for v in np.unique(venues):
        m = venues == v
        res["per_venue"][str(v)] = {
            "n": int(m.sum()),
            "skill_pct": 100.0 * (1 - err["roll20"][m].mean()
                                  / err["zero"][m].mean())}

    # ---- (d) economics under conservative assumptions --------------------
    clearing = df["clearing_price"].to_numpy()[test_idx]
    part = r20 < THRESHOLD  # pre-registered rule, signal held fixed
    res["econ_meta"] = {"participation_rate": float(part.mean()),
                        "n_participations": int(part.sum())}
    econ: dict = {}
    for bench_name, spread_bp in (("same_day", 0), ("same_day", 50),
                                  ("same_day", 100), ("prior_day", 0),
                                  ("prior_day", 50), ("prior_day", 100)):
        if bench_name == "same_day":
            settle_b = df["settle_same_day"].to_numpy()[test_idx]
            tau_b = df["tau_dec"].to_numpy()[test_idx]
        else:
            settle_b = df["settle_prev"].to_numpy()[test_idx]
            tau_b = df["tau_prev"].to_numpy()[test_idx]
        r_b = df["r_carry"].to_numpy()[test_idx] + spread_bp / 1e4
        s_star_b = settle_b * (1.0 - r_b * tau_b)
        for fee in (0.05, 0.10, 0.20):
            cost_bench = s_star_b
            cost_rule = np.where(part, clearing + fee, s_star_b)
            sav = cost_bench - cost_rule
            d = diebold_mariano(cost_rule, cost_bench, horizon=1,
                                alternative="less")
            cost_auc = clearing + fee
            d_auc = diebold_mariano(cost_rule, cost_auc, horizon=1,
                                    alternative="less")
            key = f"{bench_name}_spread{spread_bp}bp_fee{fee:.2f}"
            econ[key] = {
                "mean_eur_t_all": float(sav.mean()),
                "mean_eur_t_per_participation": float(sav[part].mean()),
                "win_rate_participations": float((sav[part] > 0).mean()),
                "p_vs_always_secondary": d.p_value,
                "p_vs_always_auction": d_auc.p_value,
                "always_auction_mean_eur_t": float((cost_bench - cost_auc).mean()),
            }
            print(f"[econ {key:32s}] mean {sav.mean():+7.4f}  "
                  f"per-part {sav[part].mean():+7.4f}  "
                  f"win {(sav[part] > 0).mean():.2f}  "
                  f"p(sec) {d.p_value:.2e}  p(auc) {d_auc.p_value:.2e}")
    res["econ_grid_rule_roll20"] = econ

    # cross-check landed econ numbers (fee 0.05, spread 0)
    landed_econ = json.loads(LANDED_ECON.read_text())
    res["econ_replication"] = {
        "prior_day_fee0.05_mean_here":
            econ["prior_day_spread0bp_fee0.05"]["mean_eur_t_all"],
        "prior_day_fee0.05_mean_landed":
            landed_econ["econ_priorday_carry_adjusted"]["rule_roll20"][
                "mean_eur_t_all_auctions"],
        "same_day_fee0.05_mean_here":
            econ["same_day_spread0bp_fee0.05"]["mean_eur_t_all"],
        "same_day_fee0.05_mean_landed":
            landed["economics"]["rule_roll20"]["mean_eur_t_all_auctions"],
    }

    OUT.write_text(json.dumps(res, indent=2, default=str))
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
