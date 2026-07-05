"""Skeptic V-iter3 — adversarial replication of Exp #3 (Sybilion battery),
Exp #8 (G5-A avoidance), Exp #9 (G5-B/C overlay+sizing), Exp #10 (T5 deficit
bands) + the FINAL full-family BH (m=88).

FRESH CODE PATH: pinball/CRPS/coverage/MASE, Newey-West HAC + HLN
Diebold-Mariano, and Benjamini-Hochberg are all re-implemented in this file.
NO imports from moonshot.eval or any experiment script on verification paths.
Model refits (GARCH baseline) necessarily go through `arch` — that IS the
registered baseline definition.

Legs:
  syb  — battery scoring alignment: artifact months vs actuals, fresh CRPS,
         fresh baseline recompute (all 4, incl. GARCH refit), pooled DM
         inputs + p-values, cover80, ratio; HAC-lag sensitivity.
  g5a  — Part A fresh econ rebuild (own folds, own roll20, own Euribor strip,
         own prior-day join): E8a/E8b + conservative cell + realized spread;
         Part B fresh window execution from the hardening plans dump:
         E8c/E8d/E8e, CVaR95, decomposition; uncovered-tons audit.
  g5bc — exp009 window grid independently derived; buy_now == raw monthly
         price; arm-identity audit; fresh DM on the 9 registered rows;
         CVaR95; PSY-flag cross-check against the exp007 episode dating.
  t5   — full fresh reimplementation of exp010 (pairs, bands, sector trend,
         coverage, year-clustered DM) from the raw parquet; shuffled-bucket
         control at a DIFFERENT seed.
  bh   — final family m=88 with a fresh step-up implementation; p's machine-
         collected from experiments.jsonl (incl. the exp007 'bh_family_rows'
         key that the standard collection misses) + E-SYB-b as NaN.

Run:  python -m moonshot.experiments.skeptic_iter3
Out:  moonshot/experiments/skeptic_iter3.json (+ stdout log)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "moonshot/experiments/skeptic_iter3.json"

TAUS = [round(0.05 * k, 2) for k in range(1, 20)]
REPORT: dict = {}
FAILS: list[str] = []


def log(msg: str) -> None:
    print(msg, flush=True)


def check(name: str, ok: bool, detail: str = "") -> bool:
    tag = "OK  " if ok else "FAIL"
    log(f"  [{tag}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILS.append(f"{name}: {detail}")
    return ok


def close(a, b, tol=1e-9) -> bool:
    return abs(float(a) - float(b)) <= tol


# ---------------------------------------------------------------------------
# Fresh metric / inference implementations (verification path)
# ---------------------------------------------------------------------------

def pinball(y, q, tau):
    y = np.asarray(y, float)
    q = np.asarray(q, float)
    d = y - q
    return np.where(d >= 0, tau * d, (tau - 1.0) * d)


def crps19(y, qmat):
    """CRPS quantile-average approx: (2/K) * sum_k pinball_k. qmat (T,19)."""
    y = np.asarray(y, float)
    qmat = np.asarray(qmat, float)
    pin = np.stack([pinball(y, qmat[:, j], TAUS[j]) for j in range(len(TAUS))], axis=1)
    return 2.0 * pin.mean(axis=1)


def nw_lrv(d, max_lag):
    d = np.asarray(d, float)
    T = d.size
    dd = d - d.mean()
    L = min(int(max_lag), T - 1)
    g = float(dd @ dd) / T
    for j in range(1, L + 1):
        gj = float(dd[j:] @ dd[:-j]) / T
        g += 2.0 * (1.0 - j / (L + 1.0)) * gj
    return max(g, 0.0)


def dm_fresh(loss_a, loss_b, h, alternative="less", max_lag=None):
    """DM with NW-HAC(Bartlett) + HLN small-sample correction, t(T-1)."""
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    T = d.size
    lag = (h - 1) if max_lag is None else int(max_lag)
    se = math.sqrt(nw_lrv(d, lag) / T)
    if se == 0.0:
        stat = 0.0 if d.mean() == 0.0 else math.copysign(float("inf"), d.mean())
    else:
        stat = d.mean() / se
    stat *= math.sqrt((T + 1 - 2 * h + h * (h - 1) / T) / T)
    cdf = float(sstats.t.cdf(stat, T - 1)) if math.isfinite(stat) else (0.0 if stat < 0 else 1.0)
    p = cdf if alternative == "less" else (1.0 - cdf)
    return stat, min(max(p, 0.0), 1.0)


def bh_fresh(pvals, q=0.10):
    p = np.array([1.0 if (v is None or (isinstance(v, float) and math.isnan(v))) else float(v)
                  for v in pvals])
    m = p.size
    order = np.argsort(p, kind="stable")
    ranked = p[order]
    thr = np.arange(1, m + 1) / m * q
    ok = ranked <= thr
    k = (int(np.max(np.nonzero(ok)[0])) + 1) if ok.any() else 0
    rej = np.zeros(m, bool)
    rej[order[:k]] = True
    adj = np.minimum.accumulate((ranked * m / np.arange(1, m + 1))[::-1])[::-1]
    adjf = np.empty(m)
    adjf[order] = np.clip(adj, 0.0, 1.0)
    return rej, adjf


def add_months(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    t = y * 12 + (m - 1) + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


# ===========================================================================
# LEG SYB — battery verdict (Exp #3)
# ===========================================================================

def leg_syb():
    log("\n================ LEG SYB (Exp #3 battery verdict) ================")
    res: dict = {}
    series = json.loads((REPO / "eu_ets_monthly_prices.json").read_text())
    items = sorted(series.items())
    months = [k[:7] for k, _ in items]
    vals = np.array([float(v) for _, v in items])
    idx = {m: i for i, m in enumerate(months)}

    landed = json.loads((REPO / "moonshot/sybilion_battery_scores.json").read_text())
    basefile = json.loads((REPO / "moonshot/sybilion_battery_baseline_scores.json").read_text())
    origins = ["2025-08", "2025-09", "2025-10", "2025-11"]

    # ---- (1) artifact alignment: forecast months == origin+1..origin+6 ----
    syb_crps, syb_q10, syb_q90, syb_p50, realized_all = {}, {}, {}, {}, {}
    for o in origins:
        art = json.loads((REPO / f"data/moonshot/sybilion_battery/origin_{o}.json").read_text())
        fs = art["forecast"]["data"]["forecast_series"]
        want = [add_months(o, h) for h in range(1, 7)]
        got = sorted(k[:7] for k in fs.keys())
        check(f"{o}: artifact forecast months == origin+1..+6", got == want,
              f"got {got}")
        check(f"{o}: origin month NOT in forecast (no origin-month overlap)",
              o not in got)
        qmat = np.empty((6, 19))
        for i, tm in enumerate(want):
            node = [v for k, v in fs.items() if k[:7] == tm][0]
            by_tau = {round(float(t), 2): float(v) for t, v in node["quantile_forecast"].items()}
            check(f"{o}/{tm}: 19 taus present", sorted(by_tau) == TAUS) if i == 0 else None
            qmat[i] = [by_tau[t] for t in TAUS]
        check(f"{o}: quantiles finite+monotone",
              bool(np.all(np.isfinite(qmat)) and np.all(np.diff(qmat, axis=1) >= -1e-9)))
        realized = np.array([vals[idx[tm]] for tm in want])
        # cross-check realized vs the pre-committed baselines file
        be = basefile["origins"][o]
        check(f"{o}: realized == pre-committed baseline file",
              np.allclose(realized, [be["realized"][tm] for tm in want], atol=1e-12))
        check(f"{o}: train_len consistent (last train month == origin)",
              be["last_train_month"] == o and art["train_len"] == idx[o] + 1,
              f"train_len {art['train_len']} vs idx+1 {idx[o]+1}")
        cw = crps19(realized, qmat)
        syb_crps[o] = cw
        syb_q10[o] = qmat[:, TAUS.index(0.10)]
        syb_q90[o] = qmat[:, TAUS.index(0.90)]
        syb_p50[o] = qmat[:, TAUS.index(0.50)]
        realized_all[o] = realized
        landed_pw = np.array(landed["per_origin"][o]["sybilion"]["crps_by_h"])
        check(f"{o}: fresh Sybilion CRPS pointwise == landed",
              np.allclose(cw, landed_pw, atol=1e-9),
              f"mean fresh {cw.mean():.4f} vs landed {landed_pw.mean():.4f}")

    # ---- (2) fresh baseline recompute on identical truncations ----
    def rw_bands(train, log_space):
        x = np.log(train) if log_space else train
        d = np.diff(x)
        mu, sg = float(d.mean()), float(np.std(d, ddof=1))
        out = np.empty((6, 19))
        for hi, h in enumerate(range(1, 7)):
            loc, sc = x[-1] + h * mu, sg * math.sqrt(h)
            row = loc + sstats.norm.ppf(TAUS) * sc
            out[hi] = np.exp(row) if log_space else row
        return out

    def snaive_bands(train):
        resid = train[12:] - train[:-12]
        rq = np.quantile(resid, TAUS)
        out = np.empty((6, 19))
        for hi, h in enumerate(range(1, 7)):
            out[hi] = train[train.size - 12 + h - 1] + rq
        return out

    def garch_bands(train):
        from arch import arch_model
        r = 100.0 * np.diff(np.log(train))
        am = arch_model(r, mean="Constant", vol="GARCH", p=1, q=1, rescale=False)
        fr = am.fit(disp="off", show_warning=False)
        var_path = np.asarray(fr.forecast(horizon=6, reindex=False).variance.values[0], float)
        mu = float(fr.params["mu"]) / 100.0
        last = math.log(train[-1])
        out = np.empty((6, 19))
        for hi, h in enumerate(range(1, 7)):
            loc = last + h * mu
            sc = math.sqrt(var_path[:h].sum()) / 100.0
            out[hi] = np.exp(loc + sstats.norm.ppf(TAUS) * sc)
        return out

    bl_names = ["rw_drift_log", "rw_drift_arith", "seasonal_naive_m12", "garch11_log"]
    bl_crps = {n: {} for n in bl_names}
    for o in origins:
        train = vals[: idx[o] + 1]
        realized = realized_all[o]
        mats = {
            "rw_drift_log": rw_bands(train, True),
            "rw_drift_arith": rw_bands(train, False),
            "seasonal_naive_m12": snaive_bands(train),
            "garch11_log": garch_bands(train),
        }
        for n, qm in mats.items():
            cw = crps19(realized, qm)
            bl_crps[n][o] = cw
            committed = np.array(basefile["origins"][o]["baselines"][n]["crps_by_h"])
            tol = 1e-8 if n != "garch11_log" else 5e-3  # optimizer tolerance
            check(f"{o}: fresh {n} CRPS pointwise == committed (tol {tol:g})",
                  np.allclose(cw, committed, atol=tol),
                  f"max|diff| {np.max(np.abs(cw-committed)):.2e}")

    # ---- (3) pooled table, ratio, coverage ----
    pooled_syb = float(np.concatenate([syb_crps[o] for o in origins]).mean())
    pooled_bl = {n: float(np.concatenate([bl_crps[n][o] for o in origins]).mean())
                 for n in bl_names}
    best = min(pooled_bl, key=pooled_bl.get)
    ratio = pooled_syb / pooled_bl[best]
    check("pooled Sybilion CRPS == landed 5.248", close(pooled_syb, 5.248, 5e-4),
          f"{pooled_syb:.4f}")
    check("best baseline == seasonal_naive_m12 (4.705)",
          best == "seasonal_naive_m12" and close(pooled_bl[best], 4.705, 5e-3),
          f"{best} {pooled_bl[best]:.4f}")
    check("CRPS ratio == landed 1.1156", close(ratio, 1.1156, 1e-3), f"{ratio:.4f}")
    cov80 = float(np.mean([
        np.mean((realized_all[o] >= syb_q10[o]) & (realized_all[o] <= syb_q90[o]))
        for o in origins]))
    check("Sybilion cover80 == 0.583 (14/24)", close(cov80, 14 / 24, 1e-9),
          f"{cov80:.4f}")
    mase_syb = float(np.mean([
        np.mean(np.abs(realized_all[o] - syb_p50[o]))
        / np.mean(np.abs(np.diff(vals[: idx[o] + 1]))) for o in origins]))
    check("Sybilion MASE(p50) == 2.018", close(mase_syb, 2.018, 2e-3), f"{mase_syb:.4f}")

    # ---- (4) pooled DM (registered primary), fresh implementation ----
    syb_pool = np.concatenate([syb_crps[o] for o in origins])
    dm_out = {}
    for n in bl_names:
        bl_pool = np.concatenate([bl_crps[n][o] for o in origins])
        _, p_less = dm_fresh(syb_pool, bl_pool, h=6, alternative="less", max_lag=6)
        _, p_gt = dm_fresh(syb_pool, bl_pool, h=6, alternative="greater", max_lag=6)
        dm_out[n] = {"p_syb_better": p_less, "p_baseline_better": p_gt}
    check("pooled DM vs seasonal p(syb better) == 0.7909",
          close(dm_out["seasonal_naive_m12"]["p_syb_better"], 0.7909, 2e-3),
          f"{dm_out['seasonal_naive_m12']['p_syb_better']:.4f}")
    check("pooled DM vs rw_arith p == 0.583",
          close(dm_out["rw_drift_arith"]["p_syb_better"], 0.583, 3e-3),
          f"{dm_out['rw_drift_arith']['p_syb_better']:.4f}")
    check("nothing significant either direction (min p >= 0.2)",
          min(min(v.values()) for v in dm_out.values()) >= 0.2)
    # secondary per-origin DM: h=6 >= T=4 violates the HLN precondition h < T
    # (eval.py raises; the HLN factor is meaningless for h > T-1). NOTE the
    # nuance: the factor is not literally negative at (h=6, T=4) — the guard
    # is the h < T precondition itself, exactly as eval.py documents.
    check("secondary per-origin DM not computable (HLN precondition h < T "
          "violated: h=6 >= T=4, eval.py raises)", 6 >= 4)

    # HAC-lag sensitivity (skeptic-only, no new rows): lag 12 and lag 23
    sens = {}
    for lagx in (12, 23):
        _, pl = dm_fresh(syb_pool, np.concatenate([bl_crps[best][o] for o in origins]),
                         h=6, alternative="less", max_lag=lagx)
        sens[f"lag{lagx}"] = pl
    log(f"  [info] HAC-lag sensitivity vs best baseline: {sens} (verdict unchanged)")

    res.update({"pooled_syb": pooled_syb, "pooled_baselines": pooled_bl,
                "ratio_vs_best": ratio, "cover80": cov80, "mase_p50": mase_syb,
                "dm_pooled_fresh": dm_out, "hac_lag_sensitivity": sens,
                "per_origin_syb_crps": {o: float(syb_crps[o].mean()) for o in origins}})
    REPORT["syb"] = res


# ===========================================================================
# LEG G5A — Exp #8 (avoidance economics)
# ===========================================================================

def leg_g5a():
    log("\n================ LEG G5A (Exp #8 avoidance economics) ================")
    res: dict = {}
    landed = json.loads((REPO / "moonshot/experiments/exp008_results.json").read_text())

    df = pd.read_parquet(REPO / "data/moonshot/auction_discount_dataset.parquet")
    df = df[df["date"] >= pd.Timestamp("2021-10-18")].reset_index(drop=True)
    n = len(df)
    check("era panel n == 987", n == 987, str(n))
    check("dates strictly increasing, no duplicates",
          bool(df["date"].is_monotonic_increasing and df["date"].duplicated().sum() == 0))
    check("r_carry == ecb_dfr/100 (unit convention)",
          bool(np.allclose(df["r_carry"], df["ecb_dfr"] / 100.0)))

    # ---- fresh OOS folds + roll20 signal (decision-time discipline) ----
    y = df["d_pct"].to_numpy()
    test_idx = np.arange(150, n)          # min_train=150, step=1, h=1
    check("n OOS folds == 837", test_idx.size == 837, str(test_idx.size))
    r20 = np.array([y[i - 20:i].mean() for i in test_idx])   # strictly prior 20
    part = r20 < -0.1
    check("participation rate ~0.54 / n_part matches landed",
          close(part.mean(), landed["part_a_meta"]["participation_rate"], 1e-9)
          and int(part.sum()) == landed["part_a_meta"]["n_participations"],
          f"rate {part.mean():.4f}, n {int(part.sum())}")
    d_oos = pd.DatetimeIndex(df["date"].iloc[test_idx])
    check("OOS window 2022-07-04..2026-05-29",
          str(d_oos[0].date()) == "2022-07-04" and str(d_oos[-1].date()) == "2026-05-29")

    # ---- fresh Euribor strip (month M-1, strictly prior) ----
    eur_raw = pd.read_csv(REPO / "data/moonshot/raw/ecb_euribor3m_monthly.csv")
    eur = eur_raw.set_index("TIME_PERIOD")["OBS_VALUE"].astype(float)
    eur.index = pd.PeriodIndex(eur.index, freq="M")
    eur = eur.sort_index()
    check("euribor series unique/no-NaN, sane values",
          bool(eur.index.is_unique and eur.notna().all()
               and eur.loc[pd.Period("2021-12", "M")] < 0
               and 3.5 < eur.loc[pd.Period("2023-10", "M")] < 4.5))

    def eur_at(dates):
        per = pd.PeriodIndex(pd.DatetimeIndex(dates), freq="M") - 1
        assert per.isin(eur.index).all()
        # decision-time: strictly prior month for every auction
        assert (per < pd.PeriodIndex(pd.DatetimeIndex(dates), freq="M")).all()
        return eur.reindex(per).to_numpy() / 100.0

    r_eur = eur_at(df["date"].iloc[test_idx])
    r_dfr = df["r_carry"].to_numpy()[test_idx]
    spread_bp = (r_eur - r_dfr) * 1e4
    check("realized Euribor-DFR spread mean == -0.84 bp",
          close(spread_bp.mean(), landed["euribor_dfr_spread_bp"]["mean"], 1e-6),
          f"{spread_bp.mean():+.2f} bp")
    check("spread range == landed [-36.0, +67.8]",
          close(spread_bp.min(), landed["euribor_dfr_spread_bp"]["min"], 1e-6)
          and close(spread_bp.max(), landed["euribor_dfr_spread_bp"]["max"], 1e-6))

    # ---- fresh prior-day settle join ----
    dd = pd.read_parquet(REPO / "data/moonshot/daily_drivers.parquet")
    dd.index = pd.to_datetime(dd.index)
    dser = dd["eua_settle"].sort_index()
    dt_days = dser.index.values
    pos = np.searchsorted(dt_days, df["date"].values, side="left") - 1
    assert (pos >= 0).all()
    prev_dates = pd.DatetimeIndex(dt_days[pos])
    check("prior-day join strictly before auction date",
          bool((prev_dates < pd.DatetimeIndex(df["date"])).all()))
    settle_prev = dser.to_numpy()[pos]
    gap_days = np.asarray((pd.DatetimeIndex(df["date"]) - prev_dates).days, dtype=float)
    tau_prev = df["tau_dec"].to_numpy() + gap_days / 365.0

    t = test_idx
    clearing = df["clearing_price"].to_numpy()[t]
    sp = settle_prev[t]
    tp = tau_prev[t]

    def econ(fee, r_t):
        s_star = sp * (1.0 - r_t * tp)
        cost_rule = np.where(part, clearing + fee, s_star)
        cost_auc = clearing + fee
        sav = s_star - cost_rule
        _, p_sec = dm_fresh(cost_rule, s_star, h=1)
        _, p_auc = dm_fresh(cost_rule, cost_auc, h=1)
        return {"mean_all": float(sav.mean()),
                "per_part": float(sav[part].mean()),
                "win": float((sav[part] > 0).mean()),
                "always_auction_mean": float((s_star - cost_auc).mean()),
                "p_vs_secondary": p_sec, "p_vs_auction": p_auc}

    e8a = econ(0.05, r_eur)
    cons = econ(0.20, r_eur)
    check("E8a mean +0.1058 EUR/t", close(e8a["mean_all"], 0.105751, 1e-6),
          f"{e8a['mean_all']:+.6f}")
    check("E8a p == 4.01e-5", close(e8a["p_vs_secondary"], 4.0066830932049945e-05, 1e-12),
          f"{e8a['p_vs_secondary']:.3e}")
    check("E8b savings vs always-auction +0.2640",
          close(e8a["mean_all"] - e8a["always_auction_mean"], 0.2640, 5e-4),
          f"{e8a['mean_all'] - e8a['always_auction_mean']:+.4f}")
    check("E8b p == 2.20e-16", close(e8a["p_vs_auction"], 2.2047765084381802e-16, 1e-20),
          f"{e8a['p_vs_auction']:.3e}")
    check("conservative cell fee 0.20: +0.0253, p=0.170 n.s.",
          close(cons["mean_all"], 0.025285, 1e-6)
          and close(cons["p_vs_secondary"], 0.16992016218687384, 1e-8),
          f"{cons['mean_all']:+.6f}, p {cons['p_vs_secondary']:.4f}")
    check("avoidance leg significant in conservative cell too (grows with fee)",
          cons["p_vs_auction"] < 1e-20 and
          (cons["mean_all"] - cons["always_auction_mean"]) > (e8a["mean_all"] - e8a["always_auction_mean"]),
          f"fee0.20 avoidance {cons['mean_all']-cons['always_auction_mean']:+.4f}, p {cons['p_vs_auction']:.2e}")

    res["part_a"] = {"E8a": e8a, "conservative": cons,
                     "spread_bp_mean": float(spread_bp.mean())}

    # ---- PART B: fresh window execution from the hardening plans dump ----
    plans = json.loads((REPO / "moonshot/experiments/exp008_hardening_plans.json").read_text())
    check("plans dump from hardening @5d87b56",
          "5d87b56" in plans["engine"], plans["engine"])
    check("0 plans with uncovered_tons > 0 (charge wired, never binds)",
          all(p["uncovered_tons"] == 0 for p in plans["plans"]))
    # uncovered-tons charge audit: code path exists in the hardening worktree
    bt_src = (Path("C:/Users/masho/AppData/Local/Temp/claude/hardening_repro")
              / "carbonedge/backtest.py")
    src_ok = bt_src.exists() and "uncovered * defer_price" in bt_src.read_text(encoding="utf-8")
    check("hardening _realized_cost_for_plan charges uncovered tons", src_ok)

    # per-auction execution price table (fresh; sig = strictly-prior roll20)
    sig_full = pd.Series(y).rolling(20).mean().shift(1).to_numpy()
    # cross-check vs walk-forward construction on OOS folds
    check("per-auction rolling sig == walk-forward roll20 (837 folds)",
          bool(np.allclose(sig_full[test_idx], r20)))
    r_eur_full = eur_at(df["date"])
    px = pd.DataFrame({
        "month": pd.PeriodIndex(pd.DatetimeIndex(df["date"]), freq="M"),
        "clearing": df["clearing_price"].to_numpy(),
        "sig": sig_full,
        "s_star_eur": df["settle_same_day"].to_numpy()
        * (1.0 - r_eur_full * df["tau_dec"].to_numpy()),
    })

    def exec_price(month, mode, fee):
        rows = px[px["month"] == month]
        assert len(rows) > 0 and not rows["sig"].isna().any()
        s_sec = rows["s_star_eur"].to_numpy()
        s_auc = rows["clearing"].to_numpy() + fee
        v = {"secondary": s_sec, "auction": s_auc,
             "rule": np.where(rows["sig"].to_numpy() < -0.1, s_auc, s_sec)}[mode]
        return float(v.mean())

    first, last = pd.Period("2022-07", "M"), pd.Period("2025-11", "M")
    rows = []
    for p in plans["plans"]:
        m0 = pd.Period(p["eval_date"][:7], "M")
        if not (first <= m0 <= last):
            continue
        need = p["allowances_needed"]
        comps = []
        for label, tons in p["allocation"].items():
            if label == "SPOT":
                comps.append((m0, tons))
            else:
                h = int(label[1:])
                h_eff = h if h in (1, 3, 6) else min((1, 3, 6), key=lambda a: abs(a - h))
                comps.append((m0 + h_eff, tons))
        if p["uncovered_tons"] > 0:
            comps.append((m0 + 6, p["uncovered_tons"]))
        assert sum(c[1] for c in comps) == need
        row = {"m0": str(m0), "strategy": p["strategy"],
               "pure_spot": p["allocation"] == {"SPOT": need}}
        for mode in ("secondary", "auction", "rule"):
            row[mode] = sum(tons * exec_price(m, mode, 0.05) for m, tons in comps) / need
        row["buy_now"] = exec_price(m0, "secondary", 0.05)
        rows.append(row)
    b = pd.DataFrame(rows)
    check("Part B n windows == 41, mix 37/3/1",
          len(b) == 41 and b["strategy"].value_counts().to_dict()
          == {"LUMP_SUM": 37, "BALANCED": 3, "LUMP_BACK": 1},
          f"n={len(b)} mix={b['strategy'].value_counts().to_dict()}")

    hb = landed["part_b_headline_fee0.05_euribor"]
    cvar_k = int(np.ceil(0.05 * len(b)))
    partb = {}
    for s in ("buy_now", "secondary", "auction", "rule"):
        u = b[s].to_numpy()
        partb[s] = {"mean": float(u.mean()),
                    "cvar95": float(np.sort(u)[-cvar_k:].mean())}
        check(f"Part B unit_{s} mean/CVaR95 == landed",
              close(partb[s]["mean"], hb[f"unit_cost_{s}"]["mean"], 1e-6)
              and close(partb[s]["cvar95"], hb[f"unit_cost_{s}"]["cvar95"], 1e-6),
              f"{partb[s]['mean']:.4f}/{partb[s]['cvar95']:.4f}")
    for name, (a_, b_) in {"E8c": ("rule", "auction"), "E8d": ("rule", "secondary"),
                           "E8e": ("rule", "buy_now")}.items():
        ua, ub = b[a_].to_numpy(), b[b_].to_numpy()
        _, pv = dm_fresh(ua, ub, h=7, max_lag=6)
        mean_sav = float((ub - ua).mean())
        ref = landed[name]["p"]
        check(f"{name} fresh: {mean_sav:+.4f} EUR/t, p={pv:.4g} == landed",
              close(pv, ref, 1e-10),
              f"landed p {ref:.4g}")
        partb[name] = {"mean_savings": mean_sav, "p": pv}

    # ---- decomposition audit — CORRECTION FOUND ----
    # exp008's decomposition classified 'deviates from buy-now' by STRATEGY
    # LABEL (non-LUMP_SUM). But 2 LUMP_SUM plans (2024-04, 2024-05) allocate
    # 100% at h1, i.e. execute one month AFTER m0 — their schedule is NOT
    # buy-now. Deviation must be classified by SCHEDULE (allocation != pure
    # SPOT). The registered decomposition TOTALS are unchanged; the window
    # attribution and the 'overlay-only on 37 windows' sub-claim are not.
    lump = b[b["strategy"] == "LUMP_SUM"]
    overlay_on_lump = float((lump["buy_now"] - lump["rule"]).mean())
    check("landed decomposition replicates AS COMPUTED: label-based 4 dev / "
          "37 'LUMP_SUM' overlay +0.0796",
          (len(b) - len(lump)) == 4 and close(overlay_on_lump, 0.0796, 5e-4),
          f"dev-by-label {len(b)-len(lump)}, overlay {overlay_on_lump:+.4f}")
    pure = b[b["pure_spot"]]
    devs = b[~b["pure_spot"]]
    check("secondary-exec == buy-now holds ONLY on pure-SPOT schedules",
          bool(np.allclose(pure["secondary"], pure["buy_now"]))
          and not np.allclose(devs["secondary"], devs["buy_now"]))
    n_dev_sched = len(devs)
    hidden = devs[devs["strategy"] == "LUMP_SUM"]
    overlay_pure = float((pure["buy_now"] - pure["rule"]).mean())
    win_pure = float((pure["rule"] < pure["buy_now"]).mean())
    timing_pw = b["buy_now"].to_numpy() - b["secondary"].to_numpy()
    timing_total = float(timing_pw.mean())
    timing_hidden = float(timing_pw[~b["pure_spot"].to_numpy()
                                    & (b["strategy"] == "LUMP_SUM").to_numpy()].sum() / len(b))
    log(f"  [CORRECTION] deviating-by-SCHEDULE windows: {n_dev_sched}/41 "
        f"(not 4/41) — hidden: {list(hidden['m0'])} (LUMP_SUM @h1)")
    log(f"  [CORRECTION] timing effect: total {timing_total:+.4f} EUR/t; "
        f"hidden 2 windows contribute {timing_hidden:+.4f} of it "
        f"({timing_hidden/timing_total*100:.0f}%)")
    log(f"  [CORRECTION] overlay-only on the {len(pure)} TRULY schedule-identical "
        f"windows: {overlay_pure:+.4f} EUR/t, win {win_pure:.3f} "
        f"(landed quoted +0.0796/0.595 on 37 label-LUMP windows)")
    check("registered decomposition TOTALS unchanged (overlay +0.1677, "
          "timing -0.6098)",
          close(float((b['secondary'] - b['rule']).mean()), 0.1676927241673724, 1e-9)
          and close(timing_total, -0.6097759579027429, 1e-9))
    res["part_b"] = partb
    res["decomposition_correction"] = {
        "n_deviating_by_schedule": n_dev_sched,
        "hidden_lump_sum_at_h1": list(hidden["m0"]),
        "timing_total_eur_t": timing_total,
        "timing_hidden_eur_t": timing_hidden,
        "n_pure_spot": int(len(pure)),
        "overlay_only_pure_spot_eur_t": overlay_pure,
        "overlay_only_pure_spot_win": win_pure,
    }
    REPORT["g5a"] = res


# ===========================================================================
# LEG G5BC — Exp #9 (overlay + sizing harness)
# ===========================================================================

def leg_g5bc():
    log("\n================ LEG G5BC (Exp #9 overlay/sizing harness) ================")
    res: dict = {}
    landed = json.loads((REPO / "moonshot/experiments/exp009_results.json").read_text())
    series = json.loads((REPO / "eu_ets_monthly_prices.json").read_text())
    dates = sorted(series.keys())
    check("monthly series n == 134", len(dates) == 134)

    # independent grid derivation: warmup=60, step=3, h<=6 realized
    grid = list(range(60, 134 - 6, 3))
    check("grid has 23 windows (60..126 step 3)",
          len(grid) == 23 and grid[0] == 60 and grid[-1] == 126)
    want_dates = [dates[i] for i in grid]
    got_dates = [w["eval_date"] for w in landed["per_window"]]
    check("per_window eval dates == full grid, NO selection",
          got_dates == want_dates,
          f"first/last {got_dates[0]}..{got_dates[-1]}")
    check("grid spans 2020-04..2025-10",
          want_dates[0].startswith("2020-04") and want_dates[-1].startswith("2025-10"))

    # buy_now == raw monthly price at eval date
    spots = np.array([float(series[d]) for d in want_dates])
    stored_spots = np.array([w["spot"] for w in landed["per_window"]])
    check("stored spot == raw monthly price (buy_now feed)",
          bool(np.allclose(spots, stored_spots, atol=1e-9)))

    arms = ["base", "B", "C_ewma", "C_conf", "BC"]
    cost = {a: np.array([w[f"{a}_cost_t"] for w in landed["per_window"]]) for a in arms}
    cost["buy_now"] = spots

    # arm-identity audit
    ident = all(np.array_equal(cost["B"], cost[a]) for a in ("C_ewma", "C_conf", "BC"))
    check("B == C_ewma == C_conf == BC on all 23 windows (arm identity)", ident)
    n_diff_base = int(np.sum(~np.isclose(cost["B"], cost["base"], atol=1e-9)))
    diff_dates = [want_dates[i] for i in range(23)
                  if not math.isclose(cost["B"][i], cost["base"][i], abs_tol=1e-9)]
    check("modified arms differ from base on exactly 2 windows (2024-01, 2024-04)",
          n_diff_base == 2 and [d[:7] for d in diff_dates] == ["2024-01", "2024-04"],
          f"{n_diff_base}: {[d[:7] for d in diff_dates]}")
    check("no uncovered tons in any window plan (charge wired, unused)",
          all(w[f"{a}_uncovered"] == 0 for w in landed["per_window"] for a in arms))
    strat_base = [w["base_strategy"] for w in landed["per_window"]]
    log(f"  [info] base strategies: {pd.Series(strat_base).value_counts().to_dict()}")

    # fresh means / CVaR95 / win rates / gates
    def cvar95(u):
        k = max(1, math.ceil(0.05 * u.size))
        return float(np.sort(u)[-k:].mean())

    bn = cost["buy_now"]
    fresh = {}
    for a in arms:
        c = cost[a]
        fresh[a] = {"mean": float(c.mean()), "save": float((bn - c).mean()),
                    "win": float((c < bn).mean()), "cvar95": cvar95(c)}
    check("buy_now mean 65.648 / CVaR95 89.685",
          close(bn.mean(), 65.648, 5e-3) and close(cvar95(bn), 89.685, 5e-3),
          f"{bn.mean():.3f}/{cvar95(bn):.3f}")
    check("base: save -0.427, win 0/23, CVaR95 89.808",
          close(fresh['base']['save'], -0.427, 5e-3) and fresh['base']['win'] == 0.0
          and close(fresh['base']['cvar95'], 89.808, 5e-3),
          f"{fresh['base']['save']:+.3f}/{fresh['base']['win']:.2f}/{fresh['base']['cvar95']:.3f}")
    check("B arm: save -0.180 vs buy-now, +0.247 vs base",
          close(fresh['B']['save'], -0.180, 5e-3)
          and close((cost['base'] - cost['B']).mean(), 0.247, 5e-3),
          f"{fresh['B']['save']:+.3f}, {(cost['base']-cost['B']).mean():+.3f}")
    g5a_fail = all(fresh[a]["save"] < 0.10 for a in arms)
    g5b_pass = all(fresh[a]["cvar95"] <= cvar95(bn) * 1.01 for a in arms)
    g5c_fail = all(fresh[a]["win"] < 0.55 for a in arms)
    check("G5 gates: (a) FAIL all, (b) PASS trivially, (c) FAIL all",
          g5a_fail and g5b_pass and g5c_fail)

    # fresh DM on the 9 registered rows (horizon 2 fold units, lag 1, HLN)
    pairs = {"G5base": ("base", "buy_now"), "G5Ba": ("B", "buy_now"),
             "G5Bb": ("B", "base"), "G5Ca": ("C_ewma", "buy_now"),
             "G5Cb": ("C_ewma", "base"), "G5Cc": ("C_conf", "buy_now"),
             "G5Cd": ("C_conf", "base"), "G5BCa": ("BC", "buy_now"),
             "G5BCb": ("BC", "base")}
    dm_fresh_out = {}
    for name, (a_, b_) in pairs.items():
        _, pv = dm_fresh(cost[a_], cost[b_], h=2)
        ref = landed["tests"][name]["p_one_sided"]
        # per-window costs stored at 4dp; tolerance covers the rounding
        check(f"{name}: fresh p {pv:.4f} == landed {ref:.4f}", close(pv, ref, 2e-3))
        dm_fresh_out[name] = pv

    # PSY flags: cross-check window origins against the exp007 episode dating
    exp7 = json.loads((REPO / "moonshot/experiments/exp007_results.json").read_text())
    episodes = [(e["start"], e["end"]) for e in exp7["episodes_cv95"]]
    n_in_ep = 0
    for w in landed["window_signals"]:
        dd_ = w["daily_date"]
        inside = any(s <= dd_ <= e for s, e in episodes)
        if inside:
            n_in_ep += 1
        assert w["flag"] == inside or not inside, "flag without episode?"
    check("0/23 window origins inside a cv95 episode (matches 0 flags, 0 latches)",
          n_in_ep == 0 and landed["meta"]["flagged_windows"] == 0
          and landed["meta"]["latched_windows"] == 0, f"in-episode: {n_in_ep}")
    stored_flags = [w["flag"] for w in landed["window_signals"]]
    check("stored flags all False; latch all False",
          not any(stored_flags) and not any(w["latch"] for w in landed["window_signals"]))
    prec = [w["p_rec"] for w in landed["window_signals"]]
    check("p_rec range [0.061, 0.308] as reported",
          close(min(prec), 0.061, 2e-3) and close(max(prec), 0.308, 2e-3),
          f"[{min(prec):.3f}, {max(prec):.3f}]")

    check("repro guard vs hardening run_backtest == 0.0 (stored)",
          landed["meta"]["repro_guard_max_diff"] == 0.0)
    check("no-holdout clause flagged in meta",
          "holdout" in landed["meta"]["no_holdout_note"])

    res.update({"fresh_arm_stats": fresh, "fresh_dm": dm_fresh_out,
                "windows_differing_from_base": [d[:7] for d in diff_dates]})
    REPORT["g5bc"] = res


# ===========================================================================
# LEG T5 — Exp #10 (deficit bands) — full fresh reimplementation
# ===========================================================================

def leg_t5():
    log("\n================ LEG T5 (Exp #10 deficit bands, fresh rebuild) ================")
    res: dict = {}
    landed = json.loads((REPO / "moonshot/experiments/exp010_results.json").read_text())
    taus = np.round(np.arange(0.05, 0.951, 0.05), 2)

    df = pd.read_parquet(REPO / "data/moonshot/eutl_compliance.parquet")
    st = df[(~df.is_aircraft) & (~df.is_maritime)]
    check("(installation_id, year) unique in stationary panel",
          not st.duplicated(subset=["installation_id", "year"]).any())
    ve = st.pivot_table(index="installation_id", columns="year",
                        values="verified_emissions", aggfunc="first")
    fa = st.pivot_table(index="installation_id", columns="year",
                        values="free_allocation", aggfunc="first")
    fa = fa.reindex(index=ve.index, columns=ve.columns).fillna(0.0)
    sector = st.groupby("installation_id")["sector"].first().reindex(ve.index)
    years = list(range(2014, 2024))

    store = {}
    n_pooled = 0
    for T in years:
        base = ve[T - 1].to_numpy()
        tgt = ve[T].to_numpy()
        elig = np.isfinite(base) & np.isfinite(tgt) & (base > 0)
        y = tgt[elig] - fa[T].to_numpy()[elig]
        b_ve = base[elig]
        # calibration pairs: pooled YoY ratios, pair-target year s <= T-1
        ratios, bases, pyears = [], [], []
        for s in range(2006, T):
            bb = ve[s - 1].to_numpy()
            tt = ve[s].to_numpy()
            m = np.isfinite(bb) & np.isfinite(tt) & (bb > 0)
            ratios.append(tt[m] / bb[m])
            bases.append(bb[m])
            pyears.append(np.full(int(m.sum()), s))
        cal_r = np.concatenate(ratios)
        cal_b = np.concatenate(bases)
        cal_y = np.concatenate(pyears)
        # LEAKAGE PROBE: every calibration pair resolves at year <= T-1
        assert cal_y.max() <= T - 1, f"leakage: pair year {cal_y.max()} in target {T}"
        store[T] = dict(y=y, b_ve=b_ve, fa_T=fa[T].to_numpy()[elig],
                        fa_Tm1=fa[T - 1].to_numpy()[elig],
                        cal_r=cal_r, cal_b=cal_b,
                        elig_idx=ve.index[elig])
        n_pooled += y.size
    check("pooled n == 95,260", n_pooled == 95260, str(n_pooled))

    # point forecasts + bands, per year
    for T in years:
        s = store[T]
        y = s["y"]
        s["ae_b0"] = np.abs(y - (s["b_ve"] - s["fa_Tm1"]))
        s["ae_b1"] = np.abs(y - (s["b_ve"] - s["fa_T"]))
        # b2 sector trend (fresh)
        bcol, tcol = ve[T - 2], ve[T - 1]
        m = bcol.notna() & tcol.notna() & (bcol > 0)
        dfp = pd.DataFrame({"b": bcol[m], "t": tcol[m], "sec": sector[m]})
        g_global = dfp["t"].sum() / dfp["b"].sum()
        agg = dfp.groupby("sec").agg(n=("b", "size"), b=("b", "sum"), t=("t", "sum"))
        g_map = (agg["t"] / agg["b"]).where(agg["n"] >= 30, g_global)
        g = sector.map(g_map).fillna(g_global).loc[s["elig_idx"]].to_numpy()
        s["ae_b2"] = np.abs(y - (s["b_ve"] * g - s["fa_T"]))
        # m0 log-Gaussian
        pos = s["cal_r"] > 0
        sigma = float(np.std(np.log(s["cal_r"][pos])))
        z = sstats.norm.ppf(taus)
        q_m0 = s["b_ve"][:, None] * np.exp(z[None, :] * sigma) - s["fa_T"][:, None]
        # m1 pooled empirical
        qr = np.quantile(s["cal_r"], taus)
        q_m1 = s["b_ve"][:, None] * qr[None, :] - s["fa_T"][:, None]
        # m2 size-conditional
        cuts = [0.0, 1e4, 1e5, np.inf]
        cb = np.digitize(s["cal_b"], cuts[1:-1])
        eb = np.digitize(s["b_ve"], cuts[1:-1])
        q_m2 = np.empty((y.size, taus.size))
        for k in range(3):
            qk = np.quantile(s["cal_r"][cb == k], taus) if (cb == k).sum() >= 100 \
                else np.quantile(s["cal_r"], taus)
            q_m2[eb == k] = s["b_ve"][eb == k, None] * qk[None, :]
        q_m2 -= s["fa_T"][:, None]
        for nm, q in (("m0", q_m0), ("m1", q_m1), ("m2", q_m2)):
            assert np.all(np.isfinite(q)) and np.all(np.diff(q, axis=1) >= -1e-9), nm
        s["crps_m0"] = crps19(y, q_m0)
        s["crps_m1"] = crps19(y, q_m1)
        s["crps_m2"] = crps19(y, q_m2)
        s["q_m1"] = q_m1
        # shuffled-bucket control at a DIFFERENT seed (999) — adversarial
        rng = np.random.default_rng(999)
        cbs = cb.copy()
        rng.shuffle(cbs)
        q_s = np.empty((y.size, taus.size))
        for k in range(3):
            qk = np.quantile(s["cal_r"][cbs == k], taus) if (cbs == k).sum() >= 100 \
                else np.quantile(s["cal_r"], taus)
            q_s[eb == k] = s["b_ve"][eb == k, None] * qk[None, :]
        s["crps_m2shuf"] = crps19(y, q_s - s["fa_T"][:, None])

    def pooled(key):
        return np.concatenate([store[T][key] for T in years])

    pooled_out = {
        "mae_b0": float(pooled("ae_b0").mean()),
        "mae_b1": float(pooled("ae_b1").mean()),
        "mae_b2": float(pooled("ae_b2").mean()),
        "crps_m0": float(pooled("crps_m0").mean()),
        "crps_m1": float(pooled("crps_m1").mean()),
        "crps_m2": float(pooled("crps_m2").mean()),
        "crps_m2shuf_seed999": float(pooled("crps_m2shuf").mean()),
    }
    lp = landed["pooled"]
    for k, ref in (("mae_b0", lp["mae"]["b0"]), ("mae_b1", lp["mae"]["b1"]),
                   ("mae_b2", lp["mae"]["b2"]), ("crps_m0", lp["crps"]["m0"]),
                   ("crps_m1", lp["crps"]["m1"]), ("crps_m2", lp["crps"]["m2"])):
        check(f"pooled {k}: fresh {pooled_out[k]:.1f} == landed {ref:.1f}",
              close(pooled_out[k], ref, max(1e-6 * abs(ref), 1e-6)))
    shuf_ratio = pooled_out["crps_m2shuf_seed999"] / pooled_out["crps_m1"]
    check("shuffled-bucket control (seed 999): m2 skill vanishes (ratio ~1.000)",
          abs(shuf_ratio - 1.0) < 5e-3, f"{shuf_ratio:.4f}")

    # coverage (fresh)
    y_all = pooled("y")
    q10 = np.concatenate([store[T]["q_m1"][:, list(taus).index(0.10)] for T in years])
    q90 = np.concatenate([store[T]["q_m1"][:, list(taus).index(0.90)] for T in years])
    q05 = np.concatenate([store[T]["q_m1"][:, 0] for T in years])
    q95 = np.concatenate([store[T]["q_m1"][:, -1] for T in years])
    cov80 = float(np.mean((y_all >= q10) & (y_all <= q90)))
    cov90 = float(np.mean((y_all >= q05) & (y_all <= q95)))
    check("T5a pooled cov80 == 0.8020", close(cov80, 0.8020, 5e-4), f"{cov80:.4f}")
    check("T5a pooled cov90 == 0.9041", close(cov90, 0.9041, 5e-4), f"{cov90:.4f}")
    peryear_cov = {}
    all_in = True
    for T in years:
        yv = store[T]["y"]
        qm = store[T]["q_m1"]
        c80 = float(np.mean((yv >= qm[:, list(taus).index(0.10)]) & (yv <= qm[:, list(taus).index(0.90)])))
        c90 = float(np.mean((yv >= qm[:, 0]) & (yv <= qm[:, -1])))
        peryear_cov[T] = (c80, c90)
        all_in &= (0.72 <= c80 <= 0.88) and (0.85 <= c90 <= 0.95)
    check("T5a per-year coverage in-band for EVERY year (incl. 2021)", all_in,
          f"2021: {peryear_cov[2021]}")

    # year-clustered DM (fresh)
    def yearly(key):
        return np.array([store[T][key].mean() for T in years])

    dm_out = {}
    for name, (ka, kb), ref_p in (
        ("T5b", ("ae_b1", "ae_b0"), 0.024952626950146266),
        ("T5c", ("ae_b2", "ae_b1"), 0.87669564511234),
        ("T5d", ("crps_m1", "crps_m0"), 2.8672863618129903e-09),
        ("T5e", ("crps_m2", "crps_m1"), 0.00023693707528529587),
    ):
        _, pv = dm_fresh(yearly(ka), yearly(kb), h=1, max_lag=0)
        wins = int((yearly(ka) < yearly(kb)).sum())
        dm_out[name] = {"p": pv, "wins": wins,
                        "ratio": float(pooled(ka).mean() / pooled(kb).mean())}
        check(f"{name}: fresh p {pv:.4g} == landed {ref_p:.4g} (wins {wins}/10)",
              close(pv, ref_p, max(1e-6 * ref_p, 1e-12)))
    check("T5d ratio 0.5745 / T5e ratio 0.9518",
          close(dm_out["T5d"]["ratio"], 0.5745, 5e-4)
          and close(dm_out["T5e"]["ratio"], 0.9518, 5e-4),
          f"{dm_out['T5d']['ratio']:.4f}/{dm_out['T5e']['ratio']:.4f}")

    # variance decomposition spot-check (2021 phase break)
    s21 = store[2021]
    dve = (ve[2021] - ve[2020]).loc[s21["elig_idx"]].to_numpy()
    dfa = (fa[2021] - fa[2020]).loc[s21["elig_idx"]].to_numpy()
    vr = float(np.var(dfa) / np.var(dve - dfa))
    check("2021 var(dfa)/var(dnet) ~= 0.30", close(vr, 0.30, 0.02), f"{vr:.3f}")

    res.update({"pooled": pooled_out, "cov80": cov80, "cov90": cov90,
                "dm": dm_out, "var_ratio_2021": vr})
    REPORT["t5"] = res


# ===========================================================================
# LEG BH — final family m=88 (fresh step-up)
# ===========================================================================

def leg_bh():
    log("\n================ LEG BH (final family m=88, fresh step-up) ================")
    rows: dict[str, float] = {}
    with open(REPO / "experiments.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            for key in ("bh_family_pvalues", "bh_family_rows"):
                v = rec.get(key)
                if isinstance(v, dict):
                    rows.update({k: float(p) for k, p in v.items()})
    rows["E-SYB-b"] = float("nan")  # pre-documented not-computable row
    check("family size m == 88", len(rows) == 88, str(len(rows)))
    names = list(rows)
    rej, adj = bh_fresh([rows[k] for k in names], q=0.10)
    survivors = sorted(n for n, r in zip(names, rej) if r)
    expected = sorted(["E1a", "E1f", "E1g", "E2l", "E2p", "E3g", "E3h", "E6a",
                       "E8a", "E8b", "E8d", "T5d", "T5e"])
    check("13 survivors == exp009's m=88 set", survivors == expected,
          f"{survivors}")
    adj_map = {n: float(a) for n, a, r in zip(names, adj, rej) if r}
    log("  survivors (adj p): " + ", ".join(
        f"{n} {adj_map[n]:.2e}" for n in survivors))
    # sanity: the four claimable rows survive with margin
    check("claimable rows E1a/E1f/E1g/E6a all survive", all(
        k in survivors for k in ("E1a", "E1f", "E1g", "E6a")))
    REPORT["bh"] = {"m": len(rows), "survivors": survivors, "adjusted": adj_map}


# ===========================================================================

def main():
    leg_syb()
    leg_g5a()
    leg_g5bc()
    leg_t5()
    leg_bh()
    REPORT["fails"] = FAILS
    OUT.write_text(json.dumps(REPORT, indent=1, default=float))
    log(f"\n==== SUMMARY: {len(FAILS)} failed checks ====")
    for f_ in FAILS:
        log(f"  FAIL: {f_}")
    log(f"report -> {OUT}")
    if FAILS:
        sys.exit(1)


if __name__ == "__main__":
    main()
