"""Exp #5 — classical-floor (task E4, RESEARCH_INPUTS.md #E4).

Classical probabilistic floor for EUA price forecasting. E3 (foundation
models / Sybilion replacement) gets NO credit unless it beats these numbers.

Data (ALL REAL, provenance):
  * daily  : ``data/moonshot/daily_drivers.parquet`` column ``eua_settle``
             (Infra D2 — real exchange futures CSV, 2,848 trading days
             2015-04-30..2026-05-29, validated vs CO2.L ret-corr 0.961).
             Drivers for the X-variant: ``ttf_gas_close`` (from 2017-10-23),
             ``coal_api2_close`` (to 2025-12-31), ``brent_close`` (full).
  * monthly: ``eu_ets_monthly_prices.json`` (repo root, 134 monthly closes
             2015-04..2026-05, validated in Exp #0). NOT
             data/raw/eua_prices_monthly.json (banned — unreliable in 2024).

Models (statsforecast): AutoARIMA, AutoETS, AutoTheta on price levels,
probabilistic via prediction intervals at level=[10..90 step 10] -> 19
quantiles p05..p95 (median := mean; rows sorted to enforce monotonicity).
X-variant: AutoARIMA with exogenous log driver levels lagged 21 TRADING days
(known at origin for every future row up to h=21 — no future covariates).

Baselines (computed on identical splits BEFORE any model — iron rule 3):
  rw_drift_log   — RW+drift on log prices, Gaussian bands sigma*sqrt(h)
                   (battery-baseline convention, PRIMARY comparator).
  rw_drift_arith — same in price differences.
  seasonal_naive — m=5 daily / m=12 monthly point + pooled empirical
                   in-sample residual quantiles (unscaled in h — documented).

Walk-forward: moonshot/eval.py splitters ONLY.
  daily  : min_train=1000, step=5, h in {1,5,21}  (fit once per origin,
           forecast 21 steps, score the h's whose split-sets contain it)
  monthly: min_train=60,  step=1, h in {1,3,6}

Metrics: CRPS (19-tau quantile approx), pinball p10/p50/p90, MASE
(season_length=1 plain-naive in-sample scale, per-fold scaled errors),
80%/90% band coverage. DM: one-sided (model < baseline) NW-HAC + HLN on
pointwise CRPS; because folds are ``step`` observations apart, the
dependence horizon in FOLD units is ceil(h/step) — passed as ``horizon`` to
``diebold_mariano`` (=> max_lag ceil(h/step)-1 and matching HLN factor).

Subcommands: baselines | daily | dailyx | monthly | shuffledx | report
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sstats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from moonshot.eval import (  # noqa: E402
    LeakageError,
    crps_quantile,
    daily_splits,
    diebold_mariano,
    mase_scale,
    monthly_splits,
    pinball_loss,
)

OUT_DIR = ROOT / "moonshot" / "experiments"
DAILY_PARQUET = ROOT / "data" / "moonshot" / "daily_drivers.parquet"
MONTHLY_JSON = ROOT / "eu_ets_monthly_prices.json"

TAUS = [round(0.05 * k, 2) for k in range(1, 20)]  # p05..p95
LEVELS = list(range(10, 100, 10))  # 10..90 -> lo/hi pairs = 18 taus + median
DAILY_HS = (1, 5, 21)
MONTHLY_HS = (1, 3, 6)
DAILY_STEP = 5
MONTHLY_STEP = 1
XLAG = 21  # trading-day lag for exogenous drivers (>= max horizon => no future info)

warnings.filterwarnings("ignore")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------


def load_daily() -> np.ndarray:
    df = pd.read_parquet(DAILY_PARQUET)
    y = df["eua_settle"].to_numpy(dtype=float)
    assert y.size == 2848 and not np.any(np.isnan(y))
    return y


def load_daily_x() -> tuple[np.ndarray, np.ndarray, dict]:
    """Contiguous subsample where all 3 lagged drivers exist.

    X_t = [log gas_{t-21}, log coal_{t-21}, log brent_{t-21}] built on the FULL
    frame, then rows gas_first+XLAG .. coal_last+XLAG selected (gas starts
    2017-10-23, coal ends 2025-12-31; the +XLAG shift makes every selected X
    row non-NaN and strictly lagged).
    """
    df = pd.read_parquet(DAILY_PARQUET)
    drivers = ["ttf_gas_close", "coal_api2_close", "brent_close"]
    xfull = np.log(df[drivers]).shift(XLAG)
    g0 = int(df.index.get_loc(df["ttf_gas_close"].first_valid_index()))
    c1 = int(df.index.get_loc(df["coal_api2_close"].last_valid_index()))
    a, b = g0 + XLAG, c1 + XLAG
    assert b < len(df)
    ysub = df["eua_settle"].to_numpy(dtype=float)[a : b + 1]
    xsub = xfull.iloc[a : b + 1].to_numpy(dtype=float)
    assert not np.any(np.isnan(ysub)) and not np.any(np.isnan(xsub))
    # leakage guard: X row t equals raw driver at absolute position t - XLAG
    raw = np.log(df[drivers]).to_numpy(dtype=float)
    for probe in (0, len(ysub) // 2, len(ysub) - 1):
        assert np.allclose(xsub[probe], raw[a + probe - XLAG]), "X lag misaligned"
    meta = {
        "start": str(df.index[a].date()),
        "end": str(df.index[b].date()),
        "n": int(len(ysub)),
        "drivers": drivers,
        "xlag_trading_days": XLAG,
    }
    return ysub, xsub, meta


def load_monthly() -> np.ndarray:
    raw = json.loads(MONTHLY_JSON.read_text())
    items = sorted(raw.items())
    y = np.array([float(v) for _, v in items], dtype=float)
    assert y.size == 134 and items[0][0][:7] == "2015-04" and items[-1][0][:7] == "2026-05"
    return y


# ---------------------------------------------------------------------------
# splits: origin -> list of valid horizons (fit once per origin)
# ---------------------------------------------------------------------------


def origin_h_map(n: int, freq: str) -> dict[int, list[int]]:
    splitter = daily_splits if freq == "daily" else monthly_splits
    hs = DAILY_HS if freq == "daily" else MONTHLY_HS
    omap: dict[int, list[int]] = {}
    for h in hs:
        for sp in splitter(n, h):
            omap.setdefault(sp.origin, []).append(h)
    return dict(sorted(omap.items()))


# ---------------------------------------------------------------------------
# quantile grids
# ---------------------------------------------------------------------------


def qrow_from_pred(pred: dict, step: int) -> np.ndarray:
    """One (19,) quantile row from a statsforecast predict dict at step (0-based)."""
    vals = {0.50: float(pred["mean"][step])}
    for lv in LEVELS:
        alpha = round((1.0 - lv / 100.0) / 2.0, 2)
        vals[alpha] = float(pred[f"lo-{lv}"][step])
        vals[round(1.0 - alpha, 2)] = float(pred[f"hi-{lv}"][step])
    row = np.array([vals[t] for t in TAUS], dtype=float)
    if np.any(np.isnan(row)):
        raise ValueError("NaN in forecast quantiles")
    return np.sort(row)  # enforce monotone (no-op for Gaussian bands)


def rw_drift_qrow(train: np.ndarray, h: int, log_space: bool) -> np.ndarray:
    x = np.log(train) if log_space else train
    d = np.diff(x)
    mu, sigma = float(np.mean(d)), float(np.std(d, ddof=1))
    loc, scale = x[-1] + h * mu, sigma * math.sqrt(h)
    row = np.array([loc + sstats.norm.ppf(t) * scale for t in TAUS])
    return np.exp(row) if log_space else row


def seasonal_naive_qrow(train: np.ndarray, h: int, m: int) -> np.ndarray:
    resid = train[m:] - train[:-m]
    k = math.ceil(h / m)
    point = float(train[train.size + h - m * k - 1])  # y_{T+h-mk}, index T-1+h-mk
    return point + np.array([np.quantile(resid, t) for t in TAUS])


# ---------------------------------------------------------------------------
# scoring
# ---------------------------------------------------------------------------


def score_row(qrow: np.ndarray, y_real: float, scale: float) -> dict:
    crps = float(crps_quantile(np.array([y_real]), qrow[None, :], taus=TAUS))
    i10, i50, i90 = TAUS.index(0.10), TAUS.index(0.50), TAUS.index(0.90)
    i05, i95 = TAUS.index(0.05), TAUS.index(0.95)
    return {
        "crps": crps,
        "pin10": float(pinball_loss([y_real], [qrow[i10]], 0.10)),
        "pin50": float(pinball_loss([y_real], [qrow[i50]], 0.50)),
        "pin90": float(pinball_loss([y_real], [qrow[i90]], 0.90)),
        "scaled_err": abs(y_real - qrow[i50]) / scale,
        "in80": int(qrow[i10] <= y_real <= qrow[i90]),
        "in90": int(qrow[i05] <= y_real <= qrow[i95]),
    }


def new_store(models: list[str], hs) -> dict:
    keys = ["crps", "pin10", "pin50", "pin90", "scaled_err", "in80", "in90"]
    return {
        m: {str(h): {"origins": [], **{k: [] for k in keys}} for h in hs} for m in models
    }


def store_add(store: dict, model: str, h: int, origin: int, rec: dict) -> None:
    slot = store[model][str(h)]
    slot["origins"].append(int(origin))
    for k, v in rec.items():
        slot[k].append(round(float(v), 8) if not isinstance(v, int) else v)


# ---------------------------------------------------------------------------
# baselines (run FIRST — iron rule 3)
# ---------------------------------------------------------------------------

BASELINE_NAMES = ["rw_drift_log", "rw_drift_arith", "seasonal_naive"]


def run_baselines(y: np.ndarray, freq: str, m_season: int, out_path: Path, meta: dict) -> None:
    omap = origin_h_map(y.size, freq)
    hs = DAILY_HS if freq == "daily" else MONTHLY_HS
    store = new_store(BASELINE_NAMES, hs)
    t0 = time.time()
    for origin, hlist in omap.items():
        train = y[: origin + 1]
        scale = mase_scale(train, 1)
        for h in hlist:
            y_real = float(y[origin + h])
            for name, qrow in (
                ("rw_drift_log", rw_drift_qrow(train, h, True)),
                ("rw_drift_arith", rw_drift_qrow(train, h, False)),
                ("seasonal_naive", seasonal_naive_qrow(train, h, m_season)),
            ):
                store_add(store, name, h, origin, score_row(qrow, y_real, scale))
    payload = {
        "meta": {
            **meta,
            "freq": freq,
            "season_m": m_season,
            "taus": TAUS,
            "n_origins": len(omap),
            "wall_s": round(time.time() - t0, 1),
        },
        "records": store,
    }
    out_path.write_text(json.dumps(payload))
    for name in BASELINE_NAMES:
        for h in hs:
            s = store[name][str(h)]
            print(
                f"[baseline {freq}] {name:16s} h={h:2d} n={len(s['crps']):4d} "
                f"CRPS={np.mean(s['crps']):.4f} MASE={np.mean(s['scaled_err']):.4f} "
                f"cov80={np.mean(s['in80']):.3f} cov90={np.mean(s['in90']):.3f}"
            )
    print(f"written -> {out_path}")


# ---------------------------------------------------------------------------
# statsforecast model workers (parallel over origins)
# ---------------------------------------------------------------------------

_G: dict = {}


def _init_daily():
    _G["y"] = load_daily()
    _G["omap"] = origin_h_map(_G["y"].size, "daily")


def _init_dailyx():
    y, x, _ = load_daily_x()
    _G["y"], _G["x"] = y, x
    _G["omap"] = origin_h_map(y.size, "daily")


def _fit_predict(model, train, h_max, x_train=None, x_future=None):
    if x_train is not None:
        model.fit(train, X=x_train)
        return model.predict(h=h_max, X=x_future, level=LEVELS)
    model.fit(train)
    return model.predict(h=h_max, level=LEVELS)


def _work_daily(origin: int) -> list[tuple]:
    from statsforecast.models import AutoARIMA, AutoETS, AutoTheta

    y, omap = _G["y"], _G["omap"]
    hlist = omap[origin]
    h_max = max(hlist)
    train = y[: origin + 1]
    scale = mase_scale(train, 1)
    out = []
    for name, mk in (
        ("auto_arima", lambda: AutoARIMA(season_length=1)),
        ("auto_ets", lambda: AutoETS(season_length=1)),
        ("auto_theta", lambda: AutoTheta(season_length=1)),
    ):
        try:
            pred = _fit_predict(mk(), train, h_max)
            for h in hlist:
                qrow = qrow_from_pred(pred, h - 1)
                out.append((name, h, origin, score_row(qrow, float(y[origin + h]), scale)))
        except Exception as e:  # record failure, do not silently drop
            out.append((name, -1, origin, {"error": repr(e)}))
    return out


def _work_dailyx(origin: int) -> list[tuple]:
    from statsforecast.models import AutoARIMA

    y, x, omap = _G["y"], _G["x"], _G["omap"]
    hlist = omap[origin]
    h_max = max(hlist)
    train = y[: origin + 1]
    scale = mase_scale(train, 1)
    out = []
    specs = [
        ("arima_plain", None, None),
        ("arima_x", x[: origin + 1], x[origin + 1 : origin + 1 + h_max]),
    ]
    for name, xt, xf in specs:
        try:
            pred = _fit_predict(AutoARIMA(season_length=1), train, h_max, xt, xf)
            for h in hlist:
                qrow = qrow_from_pred(pred, h - 1)
                out.append((name, h, origin, score_row(qrow, float(y[origin + h]), scale)))
        except Exception as e:
            out.append((name, -1, origin, {"error": repr(e)}))
    return out


def _work_shuffledx(origin: int) -> list[tuple]:
    """G1 control: ARIMAX with time-permuted X (seed 42) — skill must vanish."""
    from statsforecast.models import AutoARIMA

    y, x, omap = _G["y"], _G["x"], _G["omap"]
    rng = np.random.default_rng(42)
    xs = x[rng.permutation(x.shape[0])]
    hlist = omap[origin]
    h_max = max(hlist)
    train = y[: origin + 1]
    scale = mase_scale(train, 1)
    out = []
    try:
        pred = _fit_predict(
            AutoARIMA(season_length=1), train, h_max,
            xs[: origin + 1], xs[origin + 1 : origin + 1 + h_max],
        )
        for h in hlist:
            qrow = qrow_from_pred(pred, h - 1)
            out.append(("arima_x_shuffled", h, origin, score_row(qrow, float(y[origin + h]), scale)))
    except Exception as e:
        out.append(("arima_x_shuffled", -1, origin, {"error": repr(e)}))
    return out


def run_parallel(leg: str, out_path: Path, models: list[str], workers: int, subset_every: int = 1) -> None:
    init, work = {
        "daily": (_init_daily, _work_daily),
        "dailyx": (_init_dailyx, _work_dailyx),
        "shuffledx": (_init_dailyx, _work_shuffledx),
    }[leg]
    init()  # parent too (for omap / meta)
    omap = _G["omap"]
    origins = sorted(omap.keys())[::subset_every]
    hs = DAILY_HS
    store = new_store(models, hs)
    errors: list = []
    t0 = time.time()
    done = 0
    with ProcessPoolExecutor(max_workers=workers, initializer=init) as ex:
        for res in ex.map(work, origins, chunksize=4):
            for name, h, origin, rec in res:
                if h == -1:
                    errors.append((name, origin, rec["error"]))
                else:
                    store_add(store, name, h, origin, rec)
            done += 1
            if done % 25 == 0 or done == len(origins):
                print(f"[{leg}] {done}/{len(origins)} origins  ({time.time()-t0:.0f}s)", flush=True)
    payload = {
        "meta": {
            "leg": leg,
            "n_origins": len(origins),
            "subset_every": subset_every,
            "models": models,
            "errors": errors,
            "wall_s": round(time.time() - t0, 1),
            "x_meta": (load_daily_x()[2] if leg in ("dailyx", "shuffledx") else None),
        },
        "records": store,
    }
    out_path.write_text(json.dumps(payload))
    print(f"[{leg}] errors: {len(errors)}")
    for m in models:
        for h in hs:
            s = store[m][str(h)]
            if s["crps"]:
                print(
                    f"[{leg}] {m:16s} h={h:2d} n={len(s['crps']):4d} "
                    f"CRPS={np.mean(s['crps']):.4f} MASE={np.mean(s['scaled_err']):.4f} "
                    f"cov80={np.mean(s['in80']):.3f} cov90={np.mean(s['in90']):.3f}"
                )
    print(f"written -> {out_path}")


# ---------------------------------------------------------------------------
# monthly (sequential — tiny)
# ---------------------------------------------------------------------------


def run_monthly(out_path: Path) -> None:
    from statsforecast.models import AutoARIMA, AutoETS, AutoTheta

    y = load_monthly()
    omap = origin_h_map(y.size, "monthly")
    models = ["auto_arima", "auto_ets", "auto_theta"]
    store = new_store(models, MONTHLY_HS)
    errors: list = []
    t0 = time.time()
    for origin, hlist in omap.items():
        train = y[: origin + 1]
        scale = mase_scale(train, 1)
        h_max = max(hlist)
        for name, mk in (
            ("auto_arima", lambda: AutoARIMA(season_length=1)),
            ("auto_ets", lambda: AutoETS(season_length=1)),
            ("auto_theta", lambda: AutoTheta(season_length=1)),
        ):
            try:
                pred = _fit_predict(mk(), train, h_max)
                for h in hlist:
                    qrow = qrow_from_pred(pred, h - 1)
                    store_add(store, name, h, origin, score_row(qrow, float(y[origin + h]), scale))
            except Exception as e:
                errors.append((name, origin, repr(e)))
    payload = {
        "meta": {"leg": "monthly", "n_origins": len(omap), "errors": errors,
                 "wall_s": round(time.time() - t0, 1)},
        "records": store,
    }
    out_path.write_text(json.dumps(payload))
    print(f"[monthly] errors: {len(errors)}  wall {time.time()-t0:.0f}s")
    for m in models:
        for h in MONTHLY_HS:
            s = store[m][str(h)]
            print(
                f"[monthly] {m:12s} h={h} n={len(s['crps']):3d} "
                f"CRPS={np.mean(s['crps']):.4f} MASE={np.mean(s['scaled_err']):.4f} "
                f"cov80={np.mean(s['in80']):.3f}"
            )
    print(f"written -> {out_path}")


# ---------------------------------------------------------------------------
# report: aggregates + DM vs baselines + stability
# ---------------------------------------------------------------------------


def _aligned(a: dict, b: dict) -> tuple[np.ndarray, np.ndarray]:
    """Pointwise CRPS arrays for common origins (sorted)."""
    oa = {o: c for o, c in zip(a["origins"], a["crps"])}
    ob = {o: c for o, c in zip(b["origins"], b["crps"])}
    common = sorted(set(oa) & set(ob))
    return np.array([oa[o] for o in common]), np.array([ob[o] for o in common])


def dm_report(model_slot: dict, base_slot: dict, h: int, step: int) -> dict:
    la, lb = _aligned(model_slot, base_slot)
    fold_h = max(1, math.ceil(h / step))
    r = diebold_mariano(la, lb, horizon=fold_h, alternative="less")
    n = la.size
    half = n // 2
    chunks = np.array_split(np.arange(n), 8)
    return {
        "n": int(n),
        "crps_model": float(la.mean()),
        "crps_base": float(lb.mean()),
        "ratio": float(la.mean() / lb.mean()),
        "dm_stat_hln": round(float(r.statistic), 4),
        "p_one_sided": float(r.p_value),
        "fold_horizon_used": fold_h,
        "half1_ratio": float(la[:half].mean() / lb[:half].mean()),
        "half2_ratio": float(la[half:].mean() / lb[half:].mean()),
        "chunk_win_rate": float(np.mean([la[c].mean() < lb[c].mean() for c in chunks])),
    }


def run_report() -> None:
    out: dict = {}
    combos = [
        ("daily", "exp005_baselines_daily.json", "exp005_results_daily.json",
         ["auto_arima", "auto_ets", "auto_theta"], DAILY_HS, DAILY_STEP, True),
        ("dailyx", "exp005_baselines_dailyx.json", "exp005_results_dailyx.json",
         ["arima_plain", "arima_x"], DAILY_HS, DAILY_STEP, True),
        ("monthly", "exp005_baselines_monthly.json", "exp005_results_monthly.json",
         ["auto_arima", "auto_ets", "auto_theta"], MONTHLY_HS, MONTHLY_STEP, True),
    ]
    for leg, bfile, mfile, models, hs, step, run_dm in combos:
        bpath, mpath = OUT_DIR / bfile, OUT_DIR / mfile
        if not (bpath.exists() and mpath.exists()):
            print(f"[report] skip {leg} (missing files)")
            continue
        bl = json.loads(bpath.read_text())["records"]
        md = json.loads(mpath.read_text())
        leg_out: dict = {"errors": md["meta"]["errors"], "models": {}, "baselines": {}}
        for name in BASELINE_NAMES:
            leg_out["baselines"][name] = {
                str(h): {
                    "n": len(bl[name][str(h)]["crps"]),
                    "crps": float(np.mean(bl[name][str(h)]["crps"])),
                    "mase": float(np.mean(bl[name][str(h)]["scaled_err"])),
                    "pin10": float(np.mean(bl[name][str(h)]["pin10"])),
                    "pin50": float(np.mean(bl[name][str(h)]["pin50"])),
                    "pin90": float(np.mean(bl[name][str(h)]["pin90"])),
                    "cov80": float(np.mean(bl[name][str(h)]["in80"])),
                    "cov90": float(np.mean(bl[name][str(h)]["in90"])),
                }
                for h in hs
            }
        for m in models:
            leg_out["models"][m] = {}
            for h in hs:
                slot = md["records"][m][str(h)]
                if not slot["crps"]:
                    continue
                entry = {
                    "n": len(slot["crps"]),
                    "crps": float(np.mean(slot["crps"])),
                    "mase": float(np.mean(slot["scaled_err"])),
                    "pin10": float(np.mean(slot["pin10"])),
                    "pin50": float(np.mean(slot["pin50"])),
                    "pin90": float(np.mean(slot["pin90"])),
                    "cov80": float(np.mean(slot["in80"])),
                    "cov90": float(np.mean(slot["in90"])),
                }
                if run_dm:
                    # primary comparator: rw_drift_log for univariate legs;
                    # arima_plain for the X-variant
                    if m == "arima_x":
                        base = md["records"]["arima_plain"][str(h)]
                        entry["dm_vs"] = "arima_plain"
                    else:
                        base = bl["rw_drift_log"][str(h)]
                        entry["dm_vs"] = "rw_drift_log"
                    entry["dm"] = dm_report(slot, base, h, step)
                leg_out["models"][m][str(h)] = entry
        out[leg] = leg_out

    # shuffled-X G1 control
    spath = OUT_DIR / "exp005_results_shuffledx.json"
    if spath.exists():
        sd = json.loads(spath.read_text())
        md = json.loads((OUT_DIR / "exp005_results_dailyx.json").read_text())
        ctl = {}
        for h in DAILY_HS:
            sl = sd["records"]["arima_x_shuffled"][str(h)]
            pl = md["records"]["arima_plain"][str(h)]
            if sl["crps"]:
                la, lb = _aligned(sl, pl)
                ctl[str(h)] = {
                    "n": int(la.size),
                    "crps_shuffled": float(la.mean()),
                    "crps_plain_same_folds": float(lb.mean()),
                    "ratio": float(la.mean() / lb.mean()),
                }
        out["g1_shuffled_x"] = ctl

    # floor table: best classical CRPS per horizon + best overall
    floor = {}
    for leg, hs in (("daily", DAILY_HS), ("monthly", MONTHLY_HS)):
        if leg not in out:
            continue
        floor[leg] = {}
        for h in hs:
            cands = {
                m: v[str(h)]["crps"]
                for m, v in out[leg]["models"].items()
                if str(h) in v
            }
            bases = {b: v[str(h)]["crps"] for b, v in out[leg]["baselines"].items()}
            bc = min(cands, key=cands.get)
            bb = min(bases, key=bases.get)
            floor[leg][str(h)] = {
                "best_classical": bc,
                "best_classical_crps": cands[bc],
                "best_baseline": bb,
                "best_baseline_crps": bases[bb],
                "floor_crps_e3_must_beat": min(cands[bc], bases[bb]),
                "floor_holder": bc if cands[bc] <= bases[bb] else bb,
            }
    out["floor"] = floor

    path = OUT_DIR / "exp005_summary.json"
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(floor, indent=1))
    print(f"written -> {path}")


# ---------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["baselines", "daily", "dailyx", "monthly", "shuffledx", "report"])
    ap.add_argument("--workers", type=int, default=7)
    args = ap.parse_args()

    if args.cmd == "baselines":
        y = load_daily()
        run_baselines(y, "daily", 5, OUT_DIR / "exp005_baselines_daily.json",
                      {"series": "daily_drivers.parquet eua_settle (Infra D2, REAL)"})
        ysub, _, xmeta = load_daily_x()
        run_baselines(ysub, "daily", 5, OUT_DIR / "exp005_baselines_dailyx.json",
                      {"series": "eua_settle X-subsample", **xmeta})
        ym = load_monthly()
        run_baselines(ym, "monthly", 12, OUT_DIR / "exp005_baselines_monthly.json",
                      {"series": "eu_ets_monthly_prices.json (repo root, REAL per Exp #0)"})
    elif args.cmd == "daily":
        run_parallel("daily", OUT_DIR / "exp005_results_daily.json",
                     ["auto_arima", "auto_ets", "auto_theta"], args.workers)
    elif args.cmd == "dailyx":
        run_parallel("dailyx", OUT_DIR / "exp005_results_dailyx.json",
                     ["arima_plain", "arima_x"], args.workers)
    elif args.cmd == "shuffledx":
        run_parallel("shuffledx", OUT_DIR / "exp005_results_shuffledx.json",
                     ["arima_x_shuffled"], args.workers, subset_every=10)
    elif args.cmd == "monthly":
        run_monthly(OUT_DIR / "exp005_results_monthly.json")
    elif args.cmd == "report":
        run_report()


if __name__ == "__main__":
    main()
