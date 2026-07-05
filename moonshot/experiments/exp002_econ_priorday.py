"""Exp #2 addendum — G5-lite economic translation, PRIOR-DAY-settle benchmark.

Task spec (iteration-2 H1 b): strategy "bid at auction when predicted discount
< -0.1% (roll20 forecast)" vs "always secondary at prior-day settle" —
realized EUR/t on OOS auctions after a 0.05 EUR/t auction access fee.

Both strategies buy 1 t at every OOS auction date:
  * rule:      participate (predicted d < -0.1%) -> pay clearing_price + fee;
               else buy secondary at prior-day settle.
  * benchmark: always secondary at prior-day settle.
Savings per auction = cost_benchmark - cost_rule
                    = participate ? (S_prev - clearing - fee) : 0.

Secondary execution price variants:
  * HEADLINE "carry-adjusted": S*_prev = settle_prev * (1 - r * tau_prev) —
    buying the Dec future at prior-day settle is economically a spot purchase
    at the carry-stripped level (RESEARCH_INPUTS pitfall 3: without the strip
    the auction "discount" number is inflated by cost-of-carry).
  * SENSITIVITY "raw": settle_prev unadjusted.

Decision-time discipline: the participation signal (roll20 of past d) uses
strictly-prior auctions only; prior-day settle is strictly before the auction
day (merge_asof backward, allow_exact_matches=False). The DFR used for the
carry strip is the row's `ecb_dfr` (asof < auction date, i.e. known by the
prior trading day).

Replication guard: the same-day-S* economics of the validated run are
recomputed here and asserted to match exp002_results_validated.json to 1e-9
before any new number is reported.

Also emits the two G4-stability stats missing from the main run for the
roll20-vs-zero champion comparison: rolling 8-chunk win-rate and temporal
half-stability.

Run:  python -m moonshot.experiments.exp002_econ_priorday
Output: moonshot/experiments/exp002_econ_priorday.json + stdout report.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from moonshot.eval import LeakageError, diebold_mariano, walk_forward_splits

REPO = Path(__file__).resolve().parents[2]
DATASET = REPO / "data/moonshot/auction_discount_dataset.parquet"
DRIVERS = REPO / "data/moonshot/daily_drivers.parquet"
VALIDATED_JSON = REPO / "moonshot/experiments/exp002_results_validated.json"
OUT_JSON = REPO / "moonshot/experiments/exp002_econ_priorday.json"

ERA_START = "2021-10-18"
MIN_TRAIN = 150
FEE_EUR_T = 0.05
ECON_THRESHOLD = -0.1  # percent


def main() -> None:
    df = pd.read_parquet(DATASET)
    df = df[df["date"] >= pd.Timestamp(ERA_START)].reset_index(drop=True)
    n = len(df)

    dd = pd.read_parquet(DRIVERS)
    dd.index = pd.to_datetime(dd.index)
    dd = dd.sort_index()
    prev = (
        dd[["eua_settle"]]
        .reset_index()
        .rename(columns={"index": "prev_date", "eua_settle": "settle_prev"})
    )
    df = pd.merge_asof(
        df.sort_values("date"),
        prev,
        left_on="date",
        right_on="prev_date",
        direction="backward",
        allow_exact_matches=False,
    )
    if not (df["prev_date"] < df["date"]).all():
        raise LeakageError("prior-day settle not strictly prior")
    if df["settle_prev"].isna().any():
        raise LeakageError("NaN prior-day settle")

    # carry-adjusted prior-day secondary price (tau measured from prev_date)
    tau_prev = df["tau_dec"] + (df["date"] - df["prev_date"]).dt.days / 365.0
    df["s_star_prev"] = df["settle_prev"] * (1.0 - df["r_carry"] * tau_prev)

    y = df["d_pct"].to_numpy()
    clearing = df["clearing_price"].to_numpy()
    s_star = df["s_star"].to_numpy()
    s_star_prev = df["s_star_prev"].to_numpy()
    settle_prev = df["settle_prev"].to_numpy()
    dates = df["date"].to_numpy()

    splits = list(walk_forward_splits(n, min_train=MIN_TRAIN, step=1, horizon=1))
    test_idx = np.array([sp.test_index for sp in splits])
    y_test = y[test_idx]
    dates_test = dates[test_idx]

    # walk-forward baseline predictions (identical construction to exp002 main)
    expm = np.array([y[: sp.origin + 1].mean() for sp in splits])
    r20 = np.array([y[: sp.origin + 1][-20:].mean() for sp in splits])
    zero = np.zeros(len(splits))

    # ---- replication guard: same-day-S* economics must match landed JSON ----
    sav_all_sameday = (-y_test / 100.0) * s_star[test_idx] - FEE_EUR_T
    mean_r20_sameday = float(
        np.where(r20 < ECON_THRESHOLD, sav_all_sameday, 0.0).mean()
    )
    landed = json.loads(VALIDATED_JSON.read_text())
    ref = landed["economics"]["rule_roll20"]["mean_eur_t_all_auctions"]
    if abs(mean_r20_sameday - ref) > 1e-9:
        raise AssertionError(
            f"replication FAILED: same-day rule_roll20 {mean_r20_sameday!r} "
            f"!= landed {ref!r}"
        )
    print(f"[replication] same-day rule_roll20 mean {mean_r20_sameday:+.6f} "
          f"== landed JSON  OK")

    results = {"meta": {
        "era_start_filter": ERA_START, "n_auctions": n, "n_oos": len(splits),
        "min_train": MIN_TRAIN, "fee_eur_t": FEE_EUR_T,
        "econ_threshold_pct": ECON_THRESHOLD,
        "oos_start": str(pd.Timestamp(dates_test[0]).date()),
        "oos_end": str(pd.Timestamp(dates_test[-1]).date()),
        "oos_mean_d_pct": float(y_test.mean()),
        "replication_guard_same_day_rule_roll20": mean_r20_sameday,
    }}

    strategies = {"always_auction": None, "rule_expanding": expm,
                  "rule_roll20": r20}

    for variant, sec_price in (("carry_adjusted", s_star_prev[test_idx]),
                               ("raw", settle_prev[test_idx])):
        cost_bench = sec_price                                # always secondary
        cost_auction = clearing[test_idx] + FEE_EUR_T
        block = {"benchmark_mean_price": float(cost_bench.mean())}
        for name, pred in strategies.items():
            part = (np.ones(len(splits), dtype=bool) if pred is None
                    else pred < ECON_THRESHOLD)
            cost = np.where(part, cost_auction, cost_bench)
            sav = cost_bench - cost
            n_part = int(part.sum())
            dm_bench = diebold_mariano(cost, cost_bench, horizon=1,
                                       alternative="less")
            dm_auction = diebold_mariano(cost, cost_auction, horizon=1,
                                         alternative="less")
            block[name] = {
                "n_participations": n_part,
                "participation_rate": float(part.mean()),
                "mean_eur_t_all_auctions": float(sav.mean()),
                "mean_eur_t_per_participation":
                    float(sav[part].mean()) if n_part else 0.0,
                "win_rate_participations":
                    float((sav[part] > 0).mean()) if n_part else 0.0,
                "total_eur_per_t_sum": float(sav.sum()),
                "dm_vs_always_secondary": {"stat": dm_bench.statistic,
                                           "p": dm_bench.p_value},
                "dm_vs_always_auction": {"stat": dm_auction.statistic,
                                         "p": dm_auction.p_value},
            }
        results[f"econ_priorday_{variant}"] = block
        print(f"\n[{variant}] secondary = prior-day settle"
              f"{' * (1 - r*tau)' if variant == 'carry_adjusted' else ''}"
              f"  (mean {block['benchmark_mean_price']:.2f} EUR/t)")
        for name in strategies:
            v = block[name]
            print(f"  {name:16s} part {v['participation_rate']:.2f}  "
                  f"mean {v['mean_eur_t_all_auctions']:+.4f}  "
                  f"per-part {v['mean_eur_t_per_participation']:+.4f}  "
                  f"win {v['win_rate_participations']:.2f}  "
                  f"p(vs sec) {v['dm_vs_always_secondary']['p']:.2e}  "
                  f"p(vs auc) {v['dm_vs_always_auction']['p']:.2e}")

    # ---- G4 stability extras for roll20 vs zero (champion leg) --------------
    err_r20 = np.abs(y_test - r20)
    err_zero = np.abs(y_test - zero)
    chunks = np.array_split(np.arange(len(y_test)), 8)
    wins = sum(int(err_r20[ii].mean() < err_zero[ii].mean()) for ii in chunks)
    mid = dates_test[len(dates_test) // 2]
    halves = {}
    for hname, mask in (("H1", dates_test < mid), ("H2", dates_test >= mid)):
        m_r, m_z = float(err_r20[mask].mean()), float(err_zero[mask].mean())
        halves[hname] = {"mae_roll20": m_r, "mae_zero": m_z,
                         "skill_pct": 100.0 * (1.0 - m_r / m_z)}
    results["roll20_vs_zero_stability"] = {
        "rolling_winrate_8chunks": wins / 8.0, "half_stability": halves}
    print(f"\n[roll20 vs zero] rolling win-rate {wins}/8  "
          f"H1 skill {halves['H1']['skill_pct']:+.1f}%  "
          f"H2 skill {halves['H2']['skill_pct']:+.1f}%")

    OUT_JSON.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {OUT_JSON}")


if __name__ == "__main__":
    main()
