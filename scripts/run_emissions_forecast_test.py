"""Throwaway rigour test: ARE COMPANY CO2-EMISSIONS FORECASTABLE?

Three phases, all leakage-free:
  1. Data-quality audit: classify a stratified sample of the 30,864-company file
     as SYNTHETIC-PERIODIC (Climate-TRACE annual->monthly fixed seasonal template)
     vs GENUINELY-VARIABLE. Report % synthetic by sector/size.
  2. Forecastability backtest on genuine series: rolling-origin, MASE headline.
  3. (optional) Sybilion bounded check on a few genuine real series.

Run:  venv/Scripts/python.exe scripts/run_emissions_forecast_test.py [--phase 1|2|3|all]
Output: data/prepared/emissions_forecast_test.json
"""
import argparse
import json
import math
import os
import random
import re
import sys
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "data" / "prepared"
BIG = PREP / "all_companies_co2_timeseries.json"
OUT = PREP / "emissions_forecast_test.json"

NAMED = [
    "large_steel_salzgitter",
    "large_cement_lengerich",
    "medium_cement_deuna",
    "medium_food_nordzucker",
    "small_cement_uxheim",
    "small_steel_adolf",
]

SEED = 1337


# ──────────────────────────── helpers ────────────────────────────
def load_series(ts: dict) -> np.ndarray:
    """dict{date:val} -> ordered float array."""
    return np.array([float(ts[k]) for k in sorted(ts)], dtype=float)


def yoy_corr(v: np.ndarray) -> float:
    if len(v) <= 13:
        return float("nan")
    a, b = v[12:], v[:-12]
    if np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def seasonal_naive_mape(v: np.ndarray) -> float:
    """In-sample seasonal-naive MAPE: |y[t]-y[t-12]| / |y[t-12]|."""
    if len(v) <= 12:
        return float("nan")
    a, b = v[12:], v[:-12]
    m = b != 0
    if not m.any():
        return float("nan")
    return float(np.mean(np.abs(a[m] - b[m]) / np.abs(b[m])) * 100)


def mom_volatility(v: np.ndarray) -> float:
    """Std of month-over-month % change."""
    if len(v) < 3:
        return float("nan")
    base = v[:-1]
    m = base != 0
    if not m.any():
        return float("nan")
    return float(np.std(np.diff(v)[m] / base[m]) * 100)


def classify(v: np.ndarray) -> dict:
    """Three-tier classification.

    The original 2-class rule (YoY>=0.98 OR snMAPE<=1%) leaves a large
    NEAR-SYNTHETIC residue: series that look 'variable' by YoY corr but whose
    y[t]=y[t-12] template is still near-perfect (snMAPE a few %, MoM vol ~tiny).
    Those make seasonal-naive trivially win and contaminate the forecastability
    test. So we split GENUINELY-VARIABLE into NEAR-SYNTHETIC vs TRULY-VARIABLE.
    """
    yc = yoy_corr(v)
    sn = seasonal_naive_mape(v)
    mv = mom_volatility(v)
    # tier 1: textbook synthetic template
    is_syn = (not math.isnan(yc) and yc >= 0.98) or (not math.isnan(sn) and sn <= 1.0)
    # genuine label (original 2-class, kept for back-compat reporting)
    label = "SYNTHETIC-PERIODIC" if is_syn else "GENUINELY-VARIABLE"
    # 3-tier: TRULY-VARIABLE requires the seasonal template to genuinely fail
    # (snMAPE >= 5%) AND non-trivial month-over-month movement (>= 5%).
    if is_syn:
        tier = "SYNTHETIC-PERIODIC"
    elif (not math.isnan(sn) and sn >= 5.0) and (not math.isnan(mv) and mv >= 5.0):
        tier = "TRULY-VARIABLE"
    else:
        tier = "NEAR-SYNTHETIC"
    return {
        "yoy_corr": None if math.isnan(yc) else round(yc, 4),
        "seasonal_naive_mape_pct": None if math.isnan(sn) else round(sn, 3),
        "mom_vol_pct": None if math.isnan(mv) else round(mv, 2),
        "label": label,
        "tier": tier,
    }


def trend_strength(v: np.ndarray) -> float:
    """abs(slope*n / mean) — fractional drift across the window."""
    n = len(v)
    if n < 4 or v.mean() == 0:
        return float("nan")
    x = np.arange(n)
    slope = np.polyfit(x, v, 1)[0]
    return float(abs(slope * n) / abs(v.mean()))


# ──────────────────────────── PHASE 1: AUDIT ────────────────────────────
def phase1_audit(n_target=2400):
    print(f"[phase1] loading {BIG.name} ...", flush=True)
    with open(BIG, encoding="utf-8") as f:
        d = json.load(f)
    comps = d["companies"]
    keys = list(comps.keys())
    print(f"[phase1] {len(keys)} companies; stratifying by sector+size ...", flush=True)

    # stratify by (sector,size)
    strata = {}
    for k in keys:
        c = comps[k]
        strata.setdefault((c["sector"], c["size"]), []).append(k)

    rng = random.Random(SEED)
    total = len(keys)
    sampled = []
    for (sec, sz), klist in strata.items():
        frac = len(klist) / total
        take = max(5, round(frac * n_target))
        take = min(take, len(klist))
        sampled.extend(rng.sample(klist, take))
    rng.shuffle(sampled)
    print(f"[phase1] sampling {len(sampled)} series across {len(strata)} strata", flush=True)

    rows = []
    by_sector = {}
    by_size = {}
    overall = {"SYNTHETIC-PERIODIC": 0, "GENUINELY-VARIABLE": 0}
    TIERS = ["SYNTHETIC-PERIODIC", "NEAR-SYNTHETIC", "TRULY-VARIABLE"]
    overall_tier = {t: 0 for t in TIERS}
    by_sector_tier = {}
    by_size_tier = {}
    genuine_stats = {"mom_vol": [], "trend": [], "yoy": [], "sn_mape": [],
                     "has_real_seasonality": 0, "has_trend": 0}

    for k in sampled:
        c = comps[k]
        v = load_series(c["timeseries"])
        cl = classify(v)
        sec, sz = c["sector"], c["size"]
        rows.append({"id": k, "sector": sec, "size": sz, **cl})
        overall[cl["label"]] += 1
        overall_tier[cl["tier"]] += 1
        by_sector.setdefault(sec, {"SYNTHETIC-PERIODIC": 0, "GENUINELY-VARIABLE": 0})[cl["label"]] += 1
        by_size.setdefault(sz, {"SYNTHETIC-PERIODIC": 0, "GENUINELY-VARIABLE": 0})[cl["label"]] += 1
        by_sector_tier.setdefault(sec, {t: 0 for t in TIERS})[cl["tier"]] += 1
        by_size_tier.setdefault(sz, {t: 0 for t in TIERS})[cl["tier"]] += 1
        if cl["label"] == "GENUINELY-VARIABLE":
            if cl["mom_vol_pct"] is not None:
                genuine_stats["mom_vol"].append(cl["mom_vol_pct"])
            if cl["yoy_corr"] is not None:
                genuine_stats["yoy"].append(cl["yoy_corr"])
                # real (but imperfect) seasonality: moderately high YoY corr but not synthetic
                if cl["yoy_corr"] >= 0.5:
                    genuine_stats["has_real_seasonality"] += 1
            if cl["seasonal_naive_mape_pct"] is not None:
                genuine_stats["sn_mape"].append(cl["seasonal_naive_mape_pct"])
            t = trend_strength(v)
            if not math.isnan(t):
                genuine_stats["trend"].append(t)
                if t >= 0.30:
                    genuine_stats["has_trend"] += 1

    def pct(d):
        tot = sum(d.values())
        return {kk: round(100 * vv / tot, 1) for kk, vv in d.items()} | {"n": tot}

    def stat(arr):
        if not arr:
            return None
        a = np.array(arr)
        return {"median": round(float(np.median(a)), 2),
                "mean": round(float(np.mean(a)), 2),
                "p90": round(float(np.percentile(a, 90)), 2)}

    n_gen = overall["GENUINELY-VARIABLE"]
    audit = {
        "n_sampled": len(sampled),
        "n_strata": len(strata),
        "overall_pct": pct(overall),
        "by_sector_pct": {s: pct(v) for s, v in sorted(by_sector.items())},
        "by_size_pct": {s: pct(v) for s, v in sorted(by_size.items())},
        "overall_tier_pct": pct(overall_tier),
        "by_sector_tier_pct": {s: pct(v) for s, v in sorted(by_sector_tier.items())},
        "by_size_tier_pct": {s: pct(v) for s, v in sorted(by_size_tier.items())},
        "genuine_characterization": {
            "mom_volatility_pct": stat(genuine_stats["mom_vol"]),
            "trend_strength_frac": stat(genuine_stats["trend"]),
            "yoy_corr": stat(genuine_stats["yoy"]),
            "seasonal_naive_mape_pct": stat(genuine_stats["sn_mape"]),
            "pct_with_real_seasonality_yoy_ge_0.5": round(100 * genuine_stats["has_real_seasonality"] / n_gen, 1) if n_gen else None,
            "pct_with_trend_ge_30pct": round(100 * genuine_stats["has_trend"] / n_gen, 1) if n_gen else None,
        },
    }

    # also classify the 6 named files
    named_audit = {}
    for fn in NAMED:
        with open(PREP / f"{fn}.json", encoding="utf-8") as f:
            nd = json.load(f)
        v = load_series(nd["timeseries"])
        named_audit[fn] = {"company": nd.get("company"), "sector": nd.get("sector"),
                           "size": nd.get("size_category"), **classify(v)}

    print("[phase1] overall:", audit["overall_pct"], flush=True)
    # keep only the light fields of ALL rows so phase2/3 can reuse the genuine sample
    light_rows = [{"id": r["id"], "sector": r["sector"], "size": r["size"],
                   "label": r["label"], "tier": r["tier"]} for r in rows]
    return {"audit": audit, "named_audit": named_audit,
            "_sample_rows_head": rows[:50], "_all_rows": light_rows}


# ──────────────────────────── FORECASTERS ────────────────────────────
def fc_seasonal_naive(train, h):
    """y_hat[t+i] = y[train_end + i - 12]."""
    out = []
    n = len(train)
    for i in range(1, h + 1):
        idx = n + i - 1 - 12
        out.append(train[idx] if idx >= 0 else train[-1])
    return np.array(out)


def fc_random_walk(train, h):
    return np.full(h, train[-1])


def fc_naive_drift(train, h):
    n = len(train)
    drift = (train[-1] - train[0]) / (n - 1) if n > 1 else 0.0
    return np.array([train[-1] + drift * i for i in range(1, h + 1)])


def fc_holt_winters(train, h):
    """Holt-Winters additive seasonal (period 12). Returns (point, lo80, hi80, lo95, hi95)."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    s = np.asarray(train, dtype=float)
    seasonal = "add" if len(s) >= 24 else None
    sp = 12 if seasonal else None
    model = ExponentialSmoothing(s, trend="add", damped_trend=False,
                                 seasonal=seasonal, seasonal_periods=sp,
                                 initialization_method="estimated")
    fit = model.fit(optimized=True)
    point = np.asarray(fit.forecast(h), dtype=float)
    resid = s - fit.fittedvalues
    sig = float(np.std(resid[np.isfinite(resid)])) if len(resid) else 0.0
    return _bands(point, sig, h)


def fc_damped_trend(train, h):
    """Damped-trend exponential smoothing (no seasonality)."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    s = np.asarray(train, dtype=float)
    model = ExponentialSmoothing(s, trend="add", damped_trend=True,
                                 seasonal=None, initialization_method="estimated")
    fit = model.fit(optimized=True)
    point = np.asarray(fit.forecast(h), dtype=float)
    resid = s - fit.fittedvalues
    sig = float(np.std(resid[np.isfinite(resid)])) if len(resid) else 0.0
    return _bands(point, sig, h)


def _bands(point, sig, h):
    # widen with sqrt(horizon) like a random-walk-ish error growth
    z80, z95 = 1.2816, 1.9600
    grow = np.sqrt(np.arange(1, h + 1))
    lo80 = point - z80 * sig * grow
    hi80 = point + z80 * sig * grow
    lo95 = point - z95 * sig * grow
    hi95 = point + z95 * sig * grow
    return point, lo80, hi80, lo95, hi95


# ──────────────────────────── METRICS ────────────────────────────
def mase_scale(train):
    """In-sample MAE of the 1-step seasonal-naive (period 12) on the training window.
    Falls back to 1-step naive if <13 points. This is the MASE denominator."""
    s = np.asarray(train, dtype=float)
    if len(s) > 12:
        diffs = np.abs(s[12:] - s[:-12])
    else:
        diffs = np.abs(np.diff(s))
    sc = float(np.mean(diffs)) if len(diffs) else float("nan")
    return sc if sc and not math.isnan(sc) and sc > 0 else float("nan")


# ──────────────────────────── PHASE 2: BACKTEST ────────────────────────────
def rolling_backtest(v, name, horizons=(1, 3, 6), warmup=36):
    """Leakage-free rolling-origin. Returns per-(model,h) accumulators."""
    forecasters = {
        "seasonal_naive": (fc_seasonal_naive, False),
        "random_walk": (fc_random_walk, False),
        "naive_drift": (fc_naive_drift, False),
        "holt_winters": (fc_holt_winters, True),
        "damped_trend": (fc_damped_trend, True),
    }
    n = len(v)
    # accumulate absolute errors per model/horizon
    acc = {m: {h: {"abs_err": [], "scaled_err": [], "ape": [], "sq_err": [],
                   "cov80": [], "cov95": []} for h in horizons} for m in forecasters}

    maxh = max(horizons)
    for cutoff in range(warmup, n - 1):  # train = v[:cutoff], need at least 1 future point
        train = v[:cutoff]
        scale = mase_scale(train)
        for h in horizons:
            if cutoff + h > n:
                continue
            actual = v[cutoff:cutoff + h]
            for m, (fn, has_band) in forecasters.items():
                try:
                    if has_band:
                        point, lo80, hi80, lo95, hi95 = fn(train, h)
                    else:
                        point = fn(train, h)
                        lo80 = hi80 = lo95 = hi95 = None
                except Exception:
                    continue
                if point is None or len(point) < h:
                    continue
                # use the h-th step ahead value (the horizon point) for headline metrics
                yt = actual[h - 1]
                yh = point[h - 1]
                ae = abs(yt - yh)
                acc[m][h]["abs_err"].append(ae)
                if not math.isnan(scale):
                    acc[m][h]["scaled_err"].append(ae / scale)
                if yt != 0:
                    acc[m][h]["ape"].append(abs(yt - yh) / abs(yt))
                acc[m][h]["sq_err"].append((yt - yh) ** 2)
                if has_band and lo80 is not None:
                    acc[m][h]["cov80"].append(1.0 if lo80[h - 1] <= yt <= hi80[h - 1] else 0.0)
                    acc[m][h]["cov95"].append(1.0 if lo95[h - 1] <= yt <= hi95[h - 1] else 0.0)
    return acc


def summarize_series(acc, horizons):
    """Per-series: collapse accumulators to MASE/MAPE/RMSE/coverage per model/h."""
    res = {}
    for m, hd in acc.items():
        res[m] = {}
        for h in horizons:
            d = hd[h]
            if not d["abs_err"]:
                res[m][str(h)] = None
                continue
            res[m][str(h)] = {
                "mase": round(float(np.mean(d["scaled_err"])), 4) if d["scaled_err"] else None,
                "mape": round(float(np.mean(d["ape"]) * 100), 2) if d["ape"] else None,
                "rmse": round(float(np.sqrt(np.mean(d["sq_err"]))), 2) if d["sq_err"] else None,
                "cov80": round(float(np.mean(d["cov80"]) * 100), 1) if d["cov80"] else None,
                "cov95": round(float(np.mean(d["cov95"]) * 100), 1) if d["cov95"] else None,
                "n_folds": len(d["abs_err"]),
            }
    return res


def phase2_backtest(audit_rows, n_genuine=60, warmup=36, horizons=(1, 3, 6),
                    tier_filter="TRULY-VARIABLE"):
    """Backtest on the chosen tier. Default = TRULY-VARIABLE (the honest test:
    seasonal template genuinely fails, so beating naive means real signal)."""
    print(f"[phase2] tier_filter={tier_filter}; loading big file ...", flush=True)
    with open(BIG, encoding="utf-8") as f:
        d = json.load(f)
    comps = d["companies"]

    # ids of the chosen tier from the audit sample
    genuine_ids = [r["id"] for r in audit_rows if r.get("tier", "") == tier_filter]
    rng = random.Random(SEED + 1)
    rng.shuffle(genuine_ids)

    chosen = []
    # include named real companies that qualify for the tier
    named_series = {}
    for fn in NAMED:
        with open(PREP / f"{fn}.json", encoding="utf-8") as f:
            nd = json.load(f)
        v = load_series(nd["timeseries"])
        cl = classify(v)
        if cl["tier"] == tier_filter:
            named_series[fn] = (v, nd.get("sector"), nd.get("size_category"), cl["tier"])

    # stratify the big-file genuine sample across sectors
    by_sec = {}
    for cid in genuine_ids:
        by_sec.setdefault(comps[cid]["sector"], []).append(cid)
    # round-robin pick to balance sectors
    per_sector = max(1, n_genuine // max(1, len(by_sec)))
    for sec, lst in by_sec.items():
        chosen.extend(lst[:per_sector])
    # top up
    rng.shuffle(genuine_ids)
    for cid in genuine_ids:
        if len(chosen) >= n_genuine:
            break
        if cid not in chosen:
            chosen.append(cid)
    chosen = chosen[:n_genuine]
    print(f"[phase2] backtesting {len(named_series)} named + {len(chosen)} big-file "
          f"{tier_filter} series (warmup={warmup}, horizons={horizons})", flush=True)

    per_series = {}
    # named first
    for fn, (v, sec, sz, tier) in named_series.items():
        acc = rolling_backtest(v, fn, horizons, warmup)
        per_series[f"NAMED::{fn}"] = {"sector": sec, "size": sz, "named": True, "tier": tier,
                                      "metrics": summarize_series(acc, horizons)}
        print(f"  done NAMED {fn}", flush=True)

    for i, cid in enumerate(chosen):
        v = load_series(comps[cid]["timeseries"])
        acc = rolling_backtest(v, cid, horizons, warmup)
        per_series[cid] = {"sector": comps[cid]["sector"], "size": comps[cid]["size"],
                           "named": False, "tier": tier_filter,
                           "metrics": summarize_series(acc, horizons)}
        if (i + 1) % 10 == 0:
            print(f"  ... {i + 1}/{len(chosen)}", flush=True)

    # aggregate across series
    agg = aggregate(per_series, horizons)
    return {"per_series": per_series, "aggregate": agg,
            "config": {"warmup": warmup, "horizons": list(horizons), "tier_filter": tier_filter,
                       "n_named": len(named_series), "n_bigfile": len(chosen),
                       "n_total": len(per_series)}}


def aggregate(per_series, horizons):
    models = ["seasonal_naive", "random_walk", "naive_drift", "holt_winters", "damped_trend"]
    out = {}
    for m in models:
        out[m] = {}
        for h in horizons:
            mases, mapes, rmses, cov80s, cov95s = [], [], [], [], []
            for sid, sd in per_series.items():
                cell = sd["metrics"].get(m, {}).get(str(h))
                if not cell:
                    continue
                if cell.get("mase") is not None:
                    mases.append(cell["mase"])
                if cell.get("mape") is not None:
                    mapes.append(cell["mape"])
                if cell.get("rmse") is not None:
                    rmses.append(cell["rmse"])
                if cell.get("cov80") is not None:
                    cov80s.append(cell["cov80"])
                if cell.get("cov95") is not None:
                    cov95s.append(cell["cov95"])
            ma = np.array(mases) if mases else np.array([])
            out[m][str(h)] = {
                "n_series": len(mases),
                "median_mase": round(float(np.median(ma)), 4) if len(ma) else None,
                "mean_mase": round(float(np.mean(ma)), 4) if len(ma) else None,
                "pct_mase_lt_1": round(float(np.mean(ma < 1.0) * 100), 1) if len(ma) else None,
                "median_mape_pct": round(float(np.median(mapes)), 2) if mapes else None,
                "mean_cov80_pct": round(float(np.mean(cov80s)), 1) if cov80s else None,
                "mean_cov95_pct": round(float(np.mean(cov95s)), 1) if cov95s else None,
            }
    return out


# ──────────────────────────── PHASE 3: SYBILION ────────────────────────────
def read_sybilion_token():
    """Read token DIRECTLY from .env (ignore shell env which has a dead token)."""
    env = ROOT / ".env"
    txt = env.read_text(encoding="utf-8")
    m = re.search(r"^\s*SYBILION_API_TOKEN\s*=\s*[\"']?([^\"'\s#]+)", txt, re.MULTILINE)
    return m.group(1) if m else None


def phase3_sybilion(audit_rows, max_jobs=5, cutoff_date="2025-07-01"):
    import pandas as pd
    try:
        from sybilion import Client
    except Exception as e:
        return {"skipped": True, "reason": f"sybilion SDK import failed: {e}"}

    token = read_sybilion_token()
    if not token:
        return {"skipped": True, "reason": "no SYBILION_API_TOKEN in .env"}

    # verify funded
    try:
        client = Client(token=token)
        me = client.me()
        avail = getattr(me, "available_eur_cents", None)
        acct = getattr(me, "account_id", getattr(me, "id", "?"))
        print(f"[phase3] account={acct} available_eur_cents={avail}", flush=True)
        if not avail or avail <= 0:
            return {"skipped": True, "reason": f"token not funded (available_eur_cents={avail}, account={acct})"}
    except Exception as e:
        return {"skipped": True, "reason": f"client.me() failed: {e}"}

    # pick 3-5 TRULY-VARIABLE REAL named series with realized data after cutoff
    candidates = []
    for fn in NAMED:
        with open(PREP / f"{fn}.json", encoding="utf-8") as f:
            nd = json.load(f)
        v = load_series(nd["timeseries"])
        if classify(v)["tier"] == "TRULY-VARIABLE":
            candidates.append((fn, nd["timeseries"], nd.get("company", fn)))
        if len(candidates) >= max_jobs:
            break

    from src.sybilion.client import SybilionWrapper  # reuse caching wrapper
    wrapper = SybilionWrapper(api_token=token, cache_dir=str(PREP))

    results = {}
    spent_cents = getattr(me, "available_eur_cents", 0)
    jobs_run = 0
    cutoff = pd.Timestamp(cutoff_date)

    for fn, ts, company in candidates:
        if jobs_run >= max_jobs:
            break
        full = {pd.Timestamp(k): float(val) for k, val in ts.items()}
        s = pd.Series(full).sort_index()
        train = s[s.index <= cutoff]
        future = s[s.index > cutoff]
        # Sybilion floor: timeseries must have >= 54 + horizon monthly points.
        h = int(min(6, len(future)))
        while h >= 1 and len(train) < 54 + h:
            h -= 1
        if len(future) < 1 or h < 1:
            results[fn] = {"skipped": True,
                           "reason": f"cutoff {cutoff.date()}: train={len(train)} (floor 54+h) / "
                                     f"realized future={len(future)} insufficient"}
            continue
        print(f"[phase3] {fn}: train<= {cutoff.date()} ({len(train)} pts), forecast h={h}", flush=True)
        emis_kw = ["industrial production", "manufacturing output", "natural gas price",
                   "electricity demand", "steel production", "cement production",
                   "EU industrial activity", "energy prices"]
        title = f"Monthly CO2 emissions forecast for {company} (Climate-TRACE, tonnes)"
        if len(title) < 20:
            title = (title + " " * 20)[:60]
        try:
            art = wrapper.submit_and_wait(train, keywords=emis_kw, horizon=h,
                                          title=title,
                                          description="Monthly facility CO2 emissions in tonnes; leakage-free cutoff backtest.",
                                          backtest=False, max_wait=600, poll_interval=10)
        except Exception as e:
            import traceback
            results[fn] = {"error": str(e)[:500], "error_type": type(e).__name__,
                           "trace": traceback.format_exc()[-400:]}
            continue
        jobs_run += 1
        fs = art.forecast_series
        # extract p50/p10/p90 aligned to realized future
        rows = []
        for dt, fut_val in list(future.items())[:h]:
            key = dt.strftime("%Y-%m-%d")
            cell = fs.get(key) or fs.get(dt.strftime("%Y-%m-01"))
            if not cell:
                continue
            q = cell.get("quantile_forecast", {})

            def _q(target, default):
                # real Sybilion uses "0.50"/"0.10"/"0.90"; mock uses "0.5"/"0.1"/"0.9"
                for key in (f"{target:.2f}", f"{target:g}", str(target)):
                    if key in q:
                        return float(q[key])
                return float(default)

            p50 = _q(0.50, cell.get("forecast"))
            p10 = _q(0.10, p50)
            p90 = _q(0.90, p50)
            rows.append({"date": key, "actual": float(fut_val), "p50": p50, "p10": p10, "p90": p90})
        if not rows:
            results[fn] = {"error": "no aligned forecast points returned", "forecast_keys": list(fs.keys())[:6]}
            continue
        # metrics vs realized
        act = np.array([r["actual"] for r in rows])
        p50 = np.array([r["p50"] for r in rows])
        mape = float(np.mean(np.abs(act - p50) / np.abs(act)) * 100)
        scale = mase_scale(train.values)
        mase = float(np.mean(np.abs(act - p50)) / scale) if scale and not math.isnan(scale) else None
        cov80 = float(np.mean([(r["p10"] <= r["actual"] <= r["p90"]) for r in rows]) * 100)
        # baselines on same cutoff
        sn = fc_seasonal_naive(train.values, len(rows))
        rw = fc_random_walk(train.values, len(rows))
        sn_mape = float(np.mean(np.abs(act - sn) / np.abs(act)) * 100)
        rw_mape = float(np.mean(np.abs(act - rw) / np.abs(act)) * 100)
        sn_mase = float(np.mean(np.abs(act - sn)) / scale) if scale else None
        rw_mase = float(np.mean(np.abs(act - rw)) / scale) if scale else None
        results[fn] = {
            "company": company, "h": len(rows), "rows": rows,
            "sybilion": {"mape_pct": round(mape, 2), "mase": round(mase, 4) if mase else None,
                         "cov80_pct": round(cov80, 1)},
            "seasonal_naive": {"mape_pct": round(sn_mape, 2), "mase": round(sn_mase, 4) if sn_mase else None},
            "random_walk": {"mape_pct": round(rw_mape, 2), "mase": round(rw_mase, 4) if rw_mase else None},
            "mode": wrapper.mode,
        }
        print(f"  -> sybilion MAPE={mape:.1f}% MASE={mase} | sn MAPE={sn_mape:.1f}% rw MAPE={rw_mape:.1f}%", flush=True)

    try:
        me2 = client.me()
        spent_cents = spent_cents - getattr(me2, "available_eur_cents", spent_cents)
    except Exception:
        spent_cents = None
    return {"skipped": False, "jobs_run": jobs_run,
            "approx_spent_eur_cents": spent_cents, "results": results}


# ──────────────────────────── MAIN ────────────────────────────
def load_existing():
    if OUT.exists():
        try:
            return json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all", choices=["1", "2", "3", "all", "12"])
    ap.add_argument("--n-audit", type=int, default=2400)
    ap.add_argument("--n-genuine", type=int, default=60)
    ap.add_argument("--warmup", type=int, default=36)
    args = ap.parse_args()

    out = load_existing()

    if args.phase in ("1", "12", "all"):
        p1 = phase1_audit(args.n_audit)
        out["phase1_data_audit"] = p1
        OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"[main] phase1 saved -> {OUT}", flush=True)

    if args.phase in ("2", "12", "all"):
        full_rows = out.get("phase1_data_audit", {}).get("_all_rows")
        if not full_rows:
            print("[main] phase1 rows missing; running phase1 audit first ...", flush=True)
            p1 = phase1_audit(args.n_audit)
            out["phase1_data_audit"] = p1
            full_rows = p1["_all_rows"]
        p2 = phase2_backtest(full_rows, n_genuine=args.n_genuine, warmup=args.warmup)
        out["phase2_forecastability"] = p2
        OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"[main] phase2 saved -> {OUT}", flush=True)

    if args.phase in ("3", "all"):
        full_rows = out.get("phase1_data_audit", {}).get("_all_rows")
        if not full_rows:
            p1 = phase1_audit(args.n_audit)
            out["phase1_data_audit"] = p1
            full_rows = p1["_all_rows"]
        p3 = phase3_sybilion(full_rows)
        out["phase3_sybilion"] = p3
        OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"[main] phase3 saved -> {OUT}", flush=True)

    print("[main] DONE", flush=True)


if __name__ == "__main__":
    main()
