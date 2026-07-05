"""Sybilion battery — naive band baselines on identical truncations (iron rule 3).

Computed and committed BEFORE any Sybilion job is submitted.
Spec: moonshot/sybilion_battery_spec.md section 3.

Data: eu_ets_monthly_prices.json (repo root) — 134 monthly EUA closes
2015-04..2026-05. REAL (provenance validated in Exp #0: cross-checked vs the
real futures CSV, median |rel diff| 3.6%).

Baselines (all quantile forecasts at the 19 levels p05..p95, per origin,
horizons 1..6, using ONLY data <= origin — walk-forward, iron rule 2):
  1. rw_drift_log    — random walk with drift on log prices, Gaussian bands
                       sigma*sqrt(h) (drift/sigma from training log-returns).
  2. rw_drift_arith  — same on price differences (arithmetic space).
  3. seasonal_naive  — m=12 seasonal naive point forecast + pooled empirical
                       residual quantiles from the training window.
  4. garch11_log     — constant-mean GARCH(1,1) on training log-returns
                       (arch package); h-step log-price variance = sum of the
                       conditional variance path; Gaussian bands.

Metrics per origin (vs realized, horizons 1..6): CRPS (19-level quantile
approximation, moonshot/eval.py crps_quantile), pinball p10/p50/p90, MASE on
the p50 path (season_length=1, i.e. plain-naive in-sample scale = "vs RW"),
80% band coverage (q10..q90, 6 points per origin).

Output: moonshot/sybilion_battery_baseline_scores.json (committed — includes
the full quantile grids so every downstream score is reproducible).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy import stats as sstats

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from moonshot.eval import crps_quantile, mase, pinball_loss  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SERIES_PATH = ROOT / "eu_ets_monthly_prices.json"
OUT_PATH = ROOT / "moonshot" / "sybilion_battery_baseline_scores.json"

TAUS = [round(0.05 * k, 2) for k in range(1, 20)]  # 19 levels p05..p95

ORIGINS = [
    "2021-01", "2021-04", "2021-07", "2021-10",
    "2022-01", "2022-04", "2022-07", "2022-10",
    "2023-01", "2023-04", "2023-07", "2023-10",
    "2024-01", "2024-04", "2024-07", "2024-10",
    "2025-01", "2025-04", "2025-07",
    # 2025-08/2025-09 added iteration-2b: the API's 12-month recency rule
    # (discovered 2026-07-05, see spend log) makes all origins <= 2025-06
    # unsubmittable; these two monthly origins keep the feasible battery
    # fully scorable (targets realized through 2026-05). Computed BEFORE
    # any Sybilion job at these origins was submitted (iron rule 3).
    "2025-08", "2025-09",
    "2025-10", "2025-11",
]

HORIZONS = (1, 2, 3, 4, 5, 6)


def _add_months(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    t = y * 12 + (m - 1) + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def load_series() -> tuple[list[str], np.ndarray]:
    raw = json.loads(SERIES_PATH.read_text())
    items = sorted(raw.items())
    months = [k[:7] for k, _ in items]
    values = np.array([float(v) for _, v in items], dtype=float)
    assert len(months) == 134, f"expected 134 months, got {len(months)}"
    assert months[0] == "2015-04" and months[-1] == "2026-05"
    return months, values


def rw_drift_bands(train: np.ndarray, log_space: bool) -> dict[int, dict[float, float]]:
    """RW-with-drift Gaussian bands per horizon."""
    if log_space:
        x = np.log(train)
    else:
        x = train
    d = np.diff(x)
    mu, sigma = float(np.mean(d)), float(np.std(d, ddof=1))
    last = x[-1]
    out: dict[int, dict[float, float]] = {}
    for h in HORIZONS:
        loc = last + h * mu
        scale = sigma * np.sqrt(h)
        q = {t: float(loc + sstats.norm.ppf(t) * scale) for t in TAUS}
        if log_space:
            q = {t: float(np.exp(v)) for t, v in q.items()}
        out[h] = q
    return out


def seasonal_naive_bands(train: np.ndarray, m: int = 12) -> dict[int, dict[float, float]]:
    """Seasonal naive (lag-12) point + pooled empirical residual quantiles."""
    assert train.size > m + 6
    resid = train[m:] - train[:-m]  # in-sample seasonal-naive errors
    rq = {t: float(np.quantile(resid, t)) for t in TAUS}
    out: dict[int, dict[float, float]] = {}
    for h in HORIZONS:
        point = float(train[train.size - m + h - 1])  # y_{T+h-12}, inside train (h<=6<12)
        out[h] = {t: point + rq[t] for t in TAUS}
    return out


def garch11_bands(train: np.ndarray) -> dict[int, dict[float, float]] | None:
    """Constant-mean GARCH(1,1) on log-returns; Gaussian h-step bands."""
    try:
        from arch import arch_model
    except ImportError:
        return None
    r = 100.0 * np.diff(np.log(train))
    try:
        am = arch_model(r, mean="Constant", vol="GARCH", p=1, q=1, rescale=False)
        res = am.fit(disp="off", show_warning=False)
        fc = res.forecast(horizon=max(HORIZONS), reindex=False)
        var_path = np.asarray(fc.variance.values[0], dtype=float)  # (6,) per-step
        mu = float(res.params["mu"]) / 100.0
    except Exception:
        return None
    if not np.all(np.isfinite(var_path)) or np.any(var_path <= 0):
        return None
    last = float(np.log(train[-1]))
    out: dict[int, dict[float, float]] = {}
    for h in HORIZONS:
        loc = last + h * mu
        scale = float(np.sqrt(np.sum(var_path[:h]))) / 100.0
        out[h] = {t: float(np.exp(loc + sstats.norm.ppf(t) * scale)) for t in TAUS}
    return out


def score_bands(
    bands: dict[int, dict[float, float]],
    realized: np.ndarray,
    train: np.ndarray,
) -> dict:
    """CRPS/pinball/MASE/coverage for one origin's 6-month quantile forecast."""
    qmat = np.array([[bands[h][t] for t in TAUS] for h in HORIZONS])  # (6, 19)
    crps_pw = crps_quantile(realized, qmat, taus=TAUS, pointwise=True)
    p50 = qmat[:, TAUS.index(0.50)]
    q10 = qmat[:, TAUS.index(0.10)]
    q90 = qmat[:, TAUS.index(0.90)]
    return {
        "crps_by_h": [float(x) for x in crps_pw],
        "crps_mean": float(np.mean(crps_pw)),
        "pinball_p10": pinball_loss(realized, q10, 0.10),
        "pinball_p50": pinball_loss(realized, p50, 0.50),
        "pinball_p90": pinball_loss(realized, q90, 0.90),
        "mase_p50": mase(realized, p50, train, season_length=1),
        "n_inside_80": int(np.sum((realized >= q10) & (realized <= q90))),
        "quantiles": {
            _h_key(h): {f"{t:.2f}": float(bands[h][t]) for t in TAUS} for h in HORIZONS
        },
    }


_ORIGIN_CTX: dict = {}


def _h_key(h: int) -> str:
    return _add_months(_ORIGIN_CTX["origin"], h)


def main() -> None:
    months, values = load_series()
    idx = {m: i for i, m in enumerate(months)}

    result = {
        "meta": {
            "generated": date.today().isoformat(),
            "series": "eu_ets_monthly_prices.json (repo root, 134 monthly EUA closes 2015-04..2026-05, REAL per Exp #0)",
            "taus": TAUS,
            "horizons": list(HORIZONS),
            "origins": ORIGINS,
            "baselines": ["rw_drift_log", "rw_drift_arith", "seasonal_naive_m12", "garch11_log"],
            "notes": (
                "Walk-forward: each origin uses only observations <= origin. "
                "MASE uses season_length=1 (plain naive in-sample scale). "
                "Coverage counts realized inside [q10, q90] out of 6."
            ),
        },
        "origins": {},
    }

    for origin in ORIGINS:
        oi = idx[origin + "" if len(origin) == 7 else origin]
        train = values[: oi + 1]
        target_months = [_add_months(origin, h) for h in HORIZONS]
        for tm in target_months:
            assert tm in idx, f"realized value missing for {tm}"
        realized = np.array([values[idx[tm]] for tm in target_months])
        # leakage guard: last train month strictly before first target month
        assert months[oi] < target_months[0]

        _ORIGIN_CTX["origin"] = origin
        entry = {
            "train_len": int(train.size),
            "last_train_month": months[oi],
            "target_months": target_months,
            "realized": {tm: float(values[idx[tm]]) for tm in target_months},
            "baselines": {},
        }
        entry["baselines"]["rw_drift_log"] = score_bands(rw_drift_bands(train, True), realized, train)
        entry["baselines"]["rw_drift_arith"] = score_bands(rw_drift_bands(train, False), realized, train)
        entry["baselines"]["seasonal_naive_m12"] = score_bands(seasonal_naive_bands(train), realized, train)
        g = garch11_bands(train)
        entry["baselines"]["garch11_log"] = score_bands(g, realized, train) if g else None
        result["origins"][origin] = entry

    OUT_PATH.write_text(json.dumps(result, indent=1))

    # summary table
    names = result["meta"]["baselines"]
    print(f"{'origin':8s} " + " ".join(f"{n:>18s}" for n in names) + "   (mean CRPS)")
    for origin in ORIGINS:
        row = result["origins"][origin]["baselines"]
        cells = [f"{row[n]['crps_mean']:18.4f}" if row[n] else f"{'fit-fail':>18s}" for n in names]
        print(f"{origin:8s} " + " ".join(cells))
    for n in names:
        vals = [result["origins"][o]["baselines"][n]["crps_mean"] for o in ORIGINS if result["origins"][o]["baselines"][n]]
        cov = sum(result["origins"][o]["baselines"][n]["n_inside_80"] for o in ORIGINS if result["origins"][o]["baselines"][n])
        tot = 6 * len(vals)
        print(f"ALL {n:20s} mean-of-origin-means CRPS = {np.mean(vals):8.4f}   cover80 = {cov}/{tot} = {cov/tot:.3f}")
    print(f"\nwritten -> {OUT_PATH}")


if __name__ == "__main__":
    main()
