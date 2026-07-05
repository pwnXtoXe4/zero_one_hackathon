"""Exp #8 — g5a-avoidance: G5-A economics of the auction-AVOIDANCE overlay.

Pre-registered as G5A/exp008 in experiments.jsonl (5 BH rows E8a-E8e) BEFORE
this run. Skeptic-mandated framing (V-E1): the roll20 rule is an auction-
AVOIDANCE overlay; the vs-always-secondary leg is the fragile one; the
conservative cell (fee 0.20) must be quoted beside any headline.

PART A (auction level, n=837 OOS folds identical to exp002):
  - replication guards vs the landed exp002 artifacts at 1e-9 FIRST;
  - replace the DFR carry proxy with the REAL 3M Euribor (ECB Data Portal,
    FM.M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA, monthly average; an auction in month
    M uses the value of month M-1 => strictly prior, decision-time safe);
  - re-run the E1g economics grid {same_day, prior_day} x fee {0.05,0.10,0.20}
    with signal held FIXED at the pre-registered DFR-based roll20 (skeptic
    convention). This closes the Skeptic V-E1 "50 bp carry ambiguity" with
    the actual realized Euribor-DFR spread.
  Rows: E8a = prior_day/fee0.05 rule vs always-secondary (fragile leg),
        E8b = prior_day/fee0.05 rule vs always-auction (robust leg).

PART B (procurement-window level, HARDENING cost semantics):
  - consume exp008_hardening_plans.json (hardening worktree @5d87b56,
    run_backtest naive/warmup48/step1/seed42/asymptotic-PSY/1Mt/4000 paths,
    eval months 2022-07..2026-04);
  - venue execution: plan component at horizon h executes in month m0+h
    (SPOT -> m0; uncovered tons -> m0+6 = the hardening deferred-purchase
    charge), tons spread uniformly over ALL auction dates of the execution
    month; per-date price: rule => clearing+fee if roll20 < -0.1% else
    Euribor-carry-adjusted same-day settle s*; always-secondary => s*;
    always-auction => clearing+fee; buy-now-100% => mean s* of month m0.
  - eval months restricted to [2022-07, 2025-11] so every execution month
    lies inside the registered OOS era => n=41 overlapping windows;
    DM one-sided NW-HAC lag 6 (horizon=7) + HLN. UNDERPOWERED by design;
    inference weight stays on the n=837 Part-A rows.
  Rows: E8c = rule-plan vs always-auction-plan, E8d = vs always-secondary-
        plan, E8e = vs buy-now-100% (G5(a)). G5(b) = CVaR95 across windows
        (mean of worst 3 unit costs). G5(c) = fee embedded + conservative
        cell (fee 0.20; DFR carry sensitivity) beside every headline.

Run:  python -m moonshot.experiments.exp008_g5a_avoidance
Out:  moonshot/experiments/exp008_results.json + stdout report.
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
EURIBOR_CSV = REPO / "data/moonshot/raw/ecb_euribor3m_monthly.csv"
LANDED_VALIDATED = REPO / "moonshot/experiments/exp002_results_validated.json"
LANDED_PRIORDAY = REPO / "moonshot/experiments/exp002_econ_priorday.json"
PLANS_JSON = REPO / "moonshot/experiments/exp008_hardening_plans.json"
OUT_JSON = REPO / "moonshot/experiments/exp008_results.json"

ERA_START = "2021-10-18"
MIN_TRAIN = 150
THRESHOLD = -0.1          # percent, pre-registered participation rule
FEES = (0.05, 0.10, 0.20)
FEE_HEADLINE = 0.05
FEE_CONSERVATIVE = 0.20
WINDOW_FIRST = "2022-07"  # first eval month (registered OOS era)
WINDOW_LAST = "2025-11"   # last eval month s.t. m0+6 <= 2026-05
MAX_H = 6                 # hardening deferred-purchase horizon (months)


# --------------------------------------------------------------------------
def load_euribor() -> pd.Series:
    """ECB 3M Euribor monthly average (percent p.a.), indexed by month period.

    Provenance: https://data-api.ecb.europa.eu/service/data/FM/
    M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA?format=csvdata (fetched 2026-07-05,
    cached at data/moonshot/raw/ecb_euribor3m_monthly.csv). REAL.
    """
    raw = pd.read_csv(EURIBOR_CSV)
    s = raw.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float)
    s.index = pd.PeriodIndex(s.index, freq="M")
    s = s.sort_index()
    if not (s.index.is_unique and s.notna().all()):
        raise ValueError("euribor series has gaps/duplicates")
    # sanity: known history — negative 2015-2022, ~4% peak in 2023
    assert s.loc[pd.Period("2021-12", "M")] < 0.0
    assert 3.5 < s.loc[pd.Period("2023-10", "M")] < 4.5
    return s


def euribor_at(dates: pd.Series, eur: pd.Series) -> np.ndarray:
    """Decision-time Euribor (decimal) for each date: value of the LAST
    COMPLETED month (month-1). Monthly averages for month M are only fully
    known after M ends, so month M-1 is the newest leak-free value."""
    per = pd.PeriodIndex(pd.DatetimeIndex(dates), freq="M") - 1
    missing = ~per.isin(eur.index)
    if missing.any():
        raise LeakageError(f"no euribor for months {set(per[missing])}")
    return eur.reindex(per).to_numpy() / 100.0


def dm_pair(cost_a: np.ndarray, cost_b: np.ndarray, horizon: int) -> dict:
    d = diebold_mariano(cost_a, cost_b, horizon=horizon, alternative="less")
    return {"stat": d.statistic, "p": d.p_value}


# --------------------------------------------------------------------------
def part_a(eur: pd.Series, results: dict) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    df = pd.read_parquet(DATASET)
    df = df[df["date"] >= pd.Timestamp(ERA_START)].reset_index(drop=True)
    n = len(df)

    # r_carry must be the decimal DFR (guards the carry-unit convention)
    assert np.allclose(df["r_carry"], df["ecb_dfr"] / 100.0), \
        "r_carry != ecb_dfr/100 — unit convention changed"

    # prior-day settle join (identical to exp002_econ_priorday)
    dd = pd.read_parquet(DRIVERS)
    dd.index = pd.to_datetime(dd.index)
    prev = (dd[["eua_settle"]].sort_index().reset_index()
            .rename(columns={"index": "prev_date", "eua_settle": "settle_prev"}))
    df = pd.merge_asof(df.sort_values("date"), prev, left_on="date",
                       right_on="prev_date", direction="backward",
                       allow_exact_matches=False)
    if not (df["prev_date"] < df["date"]).all() or df["settle_prev"].isna().any():
        raise LeakageError("prior-day settle join violated")
    df["tau_prev"] = df["tau_dec"] + (df["date"] - df["prev_date"]).dt.days / 365.0

    y = df["d_pct"].to_numpy()
    splits = list(walk_forward_splits(n, min_train=MIN_TRAIN, step=1, horizon=1))
    test_idx = np.array([sp.test_index for sp in splits])
    r20 = np.array([y[: sp.origin + 1][-20:].mean() for sp in splits])
    part = r20 < THRESHOLD  # pre-registered rule, signal held FIXED (DFR-based d)

    t = test_idx
    clearing = df["clearing_price"].to_numpy()[t]
    dates_t = df["date"].iloc[t]

    # ---- replication guards vs landed artifacts (1e-9) BEFORE new numbers --
    sav_same_dfr = ((-y[t] / 100.0) * df["s_star"].to_numpy()[t]
                    - FEE_HEADLINE)
    mean_same_dfr = float(np.where(part, sav_same_dfr, 0.0).mean())
    landed_v = json.loads(LANDED_VALIDATED.read_text())
    ref_same = landed_v["economics"]["rule_roll20"]["mean_eur_t_all_auctions"]
    assert abs(mean_same_dfr - ref_same) < 1e-9, \
        f"guard 1 FAILED: {mean_same_dfr} != landed {ref_same}"

    s_star_prev_dfr = (df["settle_prev"] * (1 - df["r_carry"] * df["tau_prev"])
                       ).to_numpy()[t]
    cost_rule_prev_dfr = np.where(part, clearing + FEE_HEADLINE, s_star_prev_dfr)
    mean_prev_dfr = float((s_star_prev_dfr - cost_rule_prev_dfr).mean())
    landed_p = json.loads(LANDED_PRIORDAY.read_text())
    ref_prev = landed_p["econ_priorday_carry_adjusted"]["rule_roll20"][
        "mean_eur_t_all_auctions"]
    assert abs(mean_prev_dfr - ref_prev) < 1e-9, \
        f"guard 2 FAILED: {mean_prev_dfr} != landed {ref_prev}"
    print(f"[guards] same-day {mean_same_dfr:+.6f} == landed; "
          f"prior-day {mean_prev_dfr:+.6f} == landed  OK")

    # ---- realized Euribor-DFR spread over the OOS era ----------------------
    r_eur_t = euribor_at(dates_t, eur)
    r_dfr_t = df["r_carry"].to_numpy()[t]
    spread_bp = (r_eur_t - r_dfr_t) * 1e4
    by_year = pd.Series(spread_bp, index=pd.DatetimeIndex(dates_t).year)
    results["euribor_dfr_spread_bp"] = {
        "mean": float(spread_bp.mean()), "median": float(np.median(spread_bp)),
        "min": float(spread_bp.min()), "max": float(spread_bp.max()),
        "by_year_mean": {int(k): float(v)
                         for k, v in by_year.groupby(level=0).mean().items()},
    }
    print(f"[spread] Euribor-DFR realized: mean {spread_bp.mean():+.1f} bp, "
          f"median {np.median(spread_bp):+.1f} bp, "
          f"range [{spread_bp.min():+.1f}, {spread_bp.max():+.1f}] bp")

    # ---- econ grid: DFR (replication frame) and REAL Euribor ---------------
    grid: dict = {}
    for carry_name, r_t in (("dfr", r_dfr_t), ("euribor", r_eur_t)):
        for bench_name in ("same_day", "prior_day"):
            if bench_name == "same_day":
                settle_b = df["settle_same_day"].to_numpy()[t]
                tau_b = df["tau_dec"].to_numpy()[t]
            else:
                settle_b = df["settle_prev"].to_numpy()[t]
                tau_b = df["tau_prev"].to_numpy()[t]
            s_star_b = settle_b * (1.0 - r_t * tau_b)
            for fee in FEES:
                cost_auc = clearing + fee
                cost_rule = np.where(part, cost_auc, s_star_b)
                sav = s_star_b - cost_rule
                key = f"{carry_name}_{bench_name}_fee{fee:.2f}"
                grid[key] = {
                    "mean_eur_t_all": float(sav.mean()),
                    "mean_eur_t_per_participation": float(sav[part].mean()),
                    "win_rate_participations": float((sav[part] > 0).mean()),
                    "always_auction_mean_eur_t": float((s_star_b - cost_auc).mean()),
                    "dm_vs_always_secondary": dm_pair(cost_rule, s_star_b, 1),
                    "dm_vs_always_auction": dm_pair(cost_rule, cost_auc, 1),
                }
                g = grid[key]
                print(f"[econ {key:28s}] mean {g['mean_eur_t_all']:+8.4f}  "
                      f"per-part {g['mean_eur_t_per_participation']:+8.4f}  "
                      f"win {g['win_rate_participations']:.2f}  "
                      f"p(sec) {g['dm_vs_always_secondary']['p']:.2e}  "
                      f"p(auc) {g['dm_vs_always_auction']['p']:.2e}")
    results["part_a_meta"] = {
        "n_auctions_era": n, "n_oos": len(splits),
        "participation_rate": float(part.mean()),
        "n_participations": int(part.sum()),
        "oos_start": str(dates_t.iloc[0].date()),
        "oos_end": str(dates_t.iloc[-1].date()),
    }
    results["part_a_econ_grid"] = grid
    results["E8a"] = grid[f"euribor_prior_day_fee{FEE_HEADLINE:.2f}"][
        "dm_vs_always_secondary"]
    results["E8b"] = grid[f"euribor_prior_day_fee{FEE_HEADLINE:.2f}"][
        "dm_vs_always_auction"]
    return df, y, part


# --------------------------------------------------------------------------
def month_prices(df: pd.DataFrame, y: np.ndarray, eur: pd.Series) -> pd.DataFrame:
    """Per-auction execution prices + rule signal for EVERY era auction.

    roll20 signal_i = mean of the last 20 d_pct strictly before auction i
    (identical to the walk-forward construction — verified by the caller)."""
    sig = pd.Series(y).rolling(20).mean().shift(1).to_numpy()
    r_eur = euribor_at(df["date"], eur)
    out = pd.DataFrame({
        "date": df["date"].to_numpy(),
        "month": pd.PeriodIndex(pd.DatetimeIndex(df["date"]), freq="M"),
        "clearing": df["clearing_price"].to_numpy(),
        "sig": sig,
        "s_star_euribor": df["settle_same_day"].to_numpy()
        * (1.0 - r_eur * df["tau_dec"].to_numpy()),
        "s_star_dfr": df["s_star"].to_numpy(),
    })
    return out


def part_b(px: pd.DataFrame, results: dict) -> None:
    plans = json.loads(PLANS_JSON.read_text())
    results["part_b_engine"] = {"engine": plans["engine"],
                                "config": plans["config"]}
    first, last = pd.Period(WINDOW_FIRST, "M"), pd.Period(WINDOW_LAST, "M")

    def exec_price(month: pd.Period, mode: str, fee: float, carry: str) -> float:
        rows = px[px["month"] == month]
        if len(rows) == 0:
            raise ValueError(f"no auctions in {month}")
        if rows["sig"].isna().any():
            raise LeakageError(f"undefined roll20 signal in {month}")
        s_sec = rows[f"s_star_{carry}"].to_numpy()
        s_auc = rows["clearing"].to_numpy() + fee
        if mode == "secondary":
            v = s_sec
        elif mode == "auction":
            v = s_auc
        elif mode == "rule":
            v = np.where(rows["sig"].to_numpy() < THRESHOLD, s_auc, s_sec)
        else:
            raise ValueError(mode)
        return float(v.mean())

    def run_block(fee: float, carry: str) -> dict:
        rows = []
        for p in plans["plans"]:
            m0 = pd.Period(p["eval_date"][:7], "M")
            if not (first <= m0 <= last):
                continue
            need = p["allowances_needed"]
            comps = []  # (execution month, tons)
            for label, tons in p["allocation"].items():
                if label == "SPOT":
                    comps.append((m0, tons))
                else:
                    h = int(label[1:])
                    h_eff = h if h in (1, 3, 6) else min(
                        (1, 3, 6), key=lambda a: abs(a - h))
                    comps.append((m0 + h_eff, tons))
            if p["uncovered_tons"] > 0:      # hardening deferred-purchase charge
                comps.append((m0 + MAX_H, p["uncovered_tons"]))
            assert sum(c[1] for c in comps) == need
            row = {"m0": str(m0), "strategy": p["strategy"]}
            for mode in ("secondary", "auction", "rule"):
                row[mode] = sum(
                    tons * exec_price(m, mode, fee, carry) for m, tons in comps
                ) / need
            row["buy_now"] = exec_price(m0, "secondary", fee, carry)
            rows.append(row)
        b = pd.DataFrame(rows)
        n = len(b)
        cvar_k = int(np.ceil(0.05 * n))
        block = {"n_windows": n, "fee": fee, "carry": carry,
                 "first_m0": rows[0]["m0"], "last_m0": rows[-1]["m0"],
                 "strategy_counts": b["strategy"].value_counts().to_dict()}
        for s in ("buy_now", "secondary", "auction", "rule"):
            u = b[s].to_numpy()
            block[f"unit_cost_{s}"] = {
                "mean": float(u.mean()),
                "cvar95": float(np.sort(u)[-cvar_k:].mean()),
            }
        for a, bb in (("rule", "auction"), ("rule", "secondary"),
                      ("rule", "buy_now"), ("secondary", "buy_now")):
            ua, ub = b[a].to_numpy(), b[bb].to_numpy()
            block[f"{a}_vs_{bb}"] = {
                "mean_savings_eur_t": float((ub - ua).mean()),
                "pooled_pct": float(1.0 - ua.sum() / ub.sum()),
                "win_rate": float((ub > ua).mean()),
                "dm": dm_pair(ua, ub, MAX_H + 1),   # NW lag 6 (overlap)
            }
        return block

    headline = run_block(FEE_HEADLINE, "euribor")
    conservative = run_block(FEE_CONSERVATIVE, "euribor")
    dfr_sens = run_block(FEE_HEADLINE, "dfr")
    results["part_b_headline_fee0.05_euribor"] = headline
    results["part_b_conservative_fee0.20_euribor"] = conservative
    results["part_b_sensitivity_fee0.05_dfr"] = dfr_sens
    results["E8c"] = headline["rule_vs_auction"]["dm"]
    results["E8d"] = headline["rule_vs_secondary"]["dm"]
    results["E8e"] = headline["rule_vs_buy_now"]["dm"]

    for name, blk in (("HEADLINE fee0.05 euribor", headline),
                      ("CONSERVATIVE fee0.20 euribor", conservative),
                      ("SENSITIVITY fee0.05 dfr", dfr_sens)):
        print(f"\n[part B {name}] n={blk['n_windows']} windows "
              f"{blk['first_m0']}..{blk['last_m0']}")
        for s in ("buy_now", "secondary", "auction", "rule"):
            uc = blk[f"unit_cost_{s}"]
            print(f"  unit {s:9s} mean {uc['mean']:8.4f}  "
                  f"CVaR95 {uc['cvar95']:8.4f}")
        for k in ("rule_vs_auction", "rule_vs_secondary", "rule_vs_buy_now",
                  "secondary_vs_buy_now"):
            v = blk[k]
            print(f"  {k:22s} mean {v['mean_savings_eur_t']:+8.4f} EUR/t  "
                  f"pooled {v['pooled_pct']*100:+6.3f}%  win {v['win_rate']:.2f}  "
                  f"p {v['dm']['p']:.3g}")


# --------------------------------------------------------------------------
def main() -> None:
    results: dict = {"meta": {
        "registered_id": "G5A/exp008",
        "threshold_pct": THRESHOLD, "era_start": ERA_START,
        "euribor_source": "ECB Data Portal FM.M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA "
        "(monthly avg, percent p.a.), decision-time = month-1 value",
    }}
    eur = load_euribor()
    df, y, part = part_a(eur, results)

    # guard: per-auction rolling signal == walk-forward signal on OOS folds
    px = month_prices(df, y, eur)
    splits = list(walk_forward_splits(len(df), min_train=MIN_TRAIN, step=1,
                                      horizon=1))
    sig_wf = np.array([y[: sp.origin + 1][-20:].mean() for sp in splits])
    sig_px = px["sig"].to_numpy()[[sp.test_index for sp in splits]]
    assert np.allclose(sig_wf, sig_px), "rolling signal != walk-forward signal"
    print("[guard] per-auction rolling signal == walk-forward roll20  OK")

    part_b(px, results)

    OUT_JSON.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {OUT_JSON}")


if __name__ == "__main__":
    main()
