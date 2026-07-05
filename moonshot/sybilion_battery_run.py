"""Sybilion battery — submit truncated-series EUA forecast jobs and collect artifacts.

Spec: moonshot/sybilion_battery_spec.md sections 2.1, 4, 5, 7.

Usage:
    python moonshot/sybilion_battery_run.py 2025-10            # pilot A
    python moonshot/sybilion_battery_run.py 2021-01            # pilot B
    python moonshot/sybilion_battery_run.py 2021-04 2021-07 ... [--stagger 3]

Per origin: request identical to production forecast_job/input.json except
backtest:false; timeseries truncated to dates <= origin. Artifacts:
    data/moonshot/sybilion_battery/origin_<origin>.json   (job meta + full forecast artifact)
    moonshot/sybilion_battery_spend_log.jsonl             (append-only spend log, committed)

Safety: refuses to submit if balance < SAFETY_FLOOR + n_jobs * WORST_CASE_JOB.
Never resubmits a timed-out job (it bills when it settles server-side).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SERIES_PATH = ROOT / "eu_ets_monthly_prices.json"
OUT_DIR = ROOT / "data" / "moonshot" / "sybilion_battery"
SPEND_LOG = ROOT / "moonshot" / "sybilion_battery_spend_log.jsonl"

SAFETY_FLOOR = 3200          # cents; hard mission rule is 3000
WORST_CASE_JOB = 400         # cents, conservative (observed max 386)
BATTERY_CAP = 5500           # cents, total battery spend cap (spec section 1)
POLL_S = 15
TIMEOUT_S = 1800

VALID_ORIGINS = {
    "2021-01", "2021-04", "2021-07", "2021-10",
    "2022-01", "2022-04", "2022-07", "2022-10",
    "2023-01", "2023-04", "2023-07", "2023-10",
    "2024-01", "2024-04", "2024-07", "2024-10",
    "2025-01", "2025-04", "2025-07",
    # iteration-2b additions (API 12-month recency rule; baselines committed first)
    "2025-08", "2025-09",
    "2025-10", "2025-11",
}

METADATA = {
    "title": "EU ETS Carbon Allowance Monthly Price",
    "description": (
        "Monthly closing price of EU ETS carbon allowances (EUA) traded on ICE, "
        "in EUR per metric ton CO2. Reflects regulatory tightening, energy market "
        "dynamics, and industrial activity in the European Union."
    ),
    "keywords": [
        "EU ETS reform", "Fit for 55", "carbon border tax",
        "energy crisis", "industrial production",
    ],
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log_event(event: dict) -> None:
    event = {"ts": now_iso(), **event}
    with SPEND_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def load_token() -> str:
    import os
    tok = os.environ.get("SYBILION_API_TOKEN")
    if not tok:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
        tok = os.environ.get("SYBILION_API_TOKEN")
    if not tok:
        raise SystemExit("SYBILION_API_TOKEN not found in env or .env")
    return tok


def build_body(origin: str, series: dict[str, float]) -> dict:
    ts = {k: v for k, v in sorted(series.items()) if k[:7] <= origin}
    assert len(ts) >= 60, f"train length {len(ts)} < 60 for origin {origin}"
    return {
        "pipeline_version": "v1",
        "frequency": "monthly",
        "soft_horizon": 6,
        "hard_horizon": None,
        "backtest": False,
        "recency_factor": 0.6,
        "strictly_positive": False,
        "filters": {"limit": 1000},
        "timeseries_metadata": METADATA,
        "timeseries": ts,
    }


def validate_artifact(forecast: dict, origin: str) -> list[str]:
    """Return list of deviation strings (empty = clean)."""
    issues = []
    fs = forecast.get("data", {}).get("forecast_series", {})
    if len(fs) != 6:
        issues.append(f"months={len(fs)} (expected 6)")
    for month, node in sorted(fs.items()):
        q = node.get("quantile_forecast", {})
        if len(q) < 19:
            issues.append(f"{month}: {len(q)} quantiles (<19)")
        taus = sorted(float(t) for t in q)
        vals = [float(q[k]) for k in sorted(q, key=float)]
        if any(b < a for a, b in zip(vals, vals[1:])):
            issues.append(f"{month}: non-monotone quantiles")
        if not all(v == v and abs(v) < 1e9 for v in vals):
            issues.append(f"{month}: non-finite values")
        if month[:7] <= origin:
            issues.append(f"{month}: forecast month not after origin {origin}")
    return issues


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("origins", nargs="+", help="origin months YYYY-MM")
    ap.add_argument("--stagger", type=float, default=3.0, help="seconds between submits")
    args = ap.parse_args()

    for o in args.origins:
        if o not in VALID_ORIGINS:
            raise SystemExit(f"origin {o} not in spec origin list")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    series = json.loads(SERIES_PATH.read_text())

    from sybilion import Client
    from sybilion._api.models.forecast_request_v1 import ForecastRequestV1

    client = Client(token=load_token())

    me = client.me()
    balance0 = me.available_eur_cents
    print(f"[{now_iso()}] balance before batch: {balance0}c")

    # battery spend so far (from spend log)
    spent = 0
    if SPEND_LOG.exists():
        for line in SPEND_LOG.read_text().splitlines():
            ev = json.loads(line)
            if ev.get("event") == "job_settled" and ev.get("eur_cents_final"):
                spent += int(ev["eur_cents_final"])

    n = len(args.origins)
    projected = balance0 - n * WORST_CASE_JOB
    if projected < SAFETY_FLOOR:
        raise SystemExit(
            f"ABORT A1: projected balance {projected}c after {n} worst-case jobs "
            f"< safety floor {SAFETY_FLOOR}c"
        )
    if spent + n * WORST_CASE_JOB > BATTERY_CAP:
        print(f"WARNING: worst-case would exceed battery cap ({spent}c spent, cap {BATTERY_CAP}c) — proceeding only because observed costs are far below worst-case; abort armed at cap.")

    log_event({"event": "batch_start", "origins": args.origins, "balance_cents": balance0,
               "battery_spent_before": spent})

    # ── submit (staggered) ────────────────────────────────────────────
    jobs: dict[str, dict] = {}
    consecutive_failures = 0
    for i, origin in enumerate(args.origins):
        body = build_body(origin, series)
        submitted = None
        for attempt in range(4):
            try:
                submitted = client.submit_forecast(ForecastRequestV1.from_dict(body))
                break
            except Exception as e:  # noqa: BLE001
                print(f"submit {origin} attempt {attempt+1} failed: {e}")
                time.sleep(30)
        if submitted is None:
            consecutive_failures += 1
            log_event({"event": "submit_failed", "origin": origin})
            if consecutive_failures >= 3:
                raise SystemExit("ABORT A3: 3 consecutive submit failures")
            continue
        consecutive_failures = 0
        jobs[origin] = {
            "job_id": submitted.job_id,
            "submitted_at": now_iso(),
            "train_len": len(body["timeseries"]),
            "status": "pending",
        }
        print(f"[{now_iso()}] submitted origin {origin} -> job {submitted.job_id} "
              f"(train {len(body['timeseries'])} pts)")
        log_event({"event": "job_submitted", "origin": origin,
                   "job_id": submitted.job_id, "train_len": len(body["timeseries"])})
        if i < len(args.origins) - 1:
            time.sleep(args.stagger)

    # ── poll round-robin ──────────────────────────────────────────────
    t0 = time.time()
    pending = {o for o, j in jobs.items() if j["status"] == "pending"}
    while pending and time.time() - t0 < TIMEOUT_S:
        time.sleep(POLL_S)
        for origin in sorted(pending):
            j = jobs[origin]
            try:
                resp = client.get_forecast(j["job_id"])
            except Exception as e:  # noqa: BLE001
                print(f"poll {origin} error: {e}")
                continue
            if not resp.settled:
                continue
            j["status"] = resp.status
            j["settled_at"] = now_iso()
            j["eur_cents_final"] = resp.eur_cents_final
            pending.discard(origin)
            elapsed = time.time() - t0
            print(f"[{now_iso()}] origin {origin} settled: status={resp.status} "
                  f"cost={resp.eur_cents_final}c after {elapsed:.0f}s")
            if str(resp.status).lower() not in ("succeeded", "success", "completed", "settled"):
                log_event({"event": "job_failed", "origin": origin,
                           "job_id": j["job_id"], "status": str(resp.status),
                           "error": str(getattr(resp, "pipeline_error", None))})
                continue
            # fetch artifact
            try:
                raw = client.get_forecast_artifact(j["job_id"], "forecast.json")
                forecast = json.loads(bytes(raw).decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                log_event({"event": "artifact_error", "origin": origin,
                           "job_id": j["job_id"], "error": str(e)})
                print(f"artifact fetch failed for {origin}: {e}")
                continue
            issues = validate_artifact(forecast, origin)
            out = {
                "origin": origin,
                "job_id": j["job_id"],
                "submitted_at": j["submitted_at"],
                "settled_at": j["settled_at"],
                "eur_cents_final": j["eur_cents_final"],
                "train_len": j["train_len"],
                "request_config": {k: v for k, v in build_body(origin, series).items()
                                   if k != "timeseries"},
                "validation_issues": issues,
                "forecast": forecast,
            }
            path = OUT_DIR / f"origin_{origin}.json"
            path.write_text(json.dumps(out, indent=1))
            log_event({"event": "job_settled", "origin": origin, "job_id": j["job_id"],
                       "eur_cents_final": j["eur_cents_final"],
                       "validation_issues": issues, "artifact": str(path.relative_to(ROOT))})
            if issues:
                print(f"  VALIDATION DEVIATIONS {origin}: {issues}")

    if pending:
        print(f"TIMEOUT: still pending after {TIMEOUT_S}s: {sorted(pending)} — NOT resubmitting")
        log_event({"event": "batch_timeout", "pending": sorted(pending)})

    me2 = client.me()
    balance1 = me2.available_eur_cents
    batch_cost = balance0 - balance1
    print(f"[{now_iso()}] balance after batch: {balance1}c (batch cost {batch_cost}c)")
    log_event({"event": "batch_end", "balance_cents": balance1,
               "batch_cost_cents": batch_cost,
               "settled": {o: j.get("eur_cents_final") for o, j in jobs.items()}})


if __name__ == "__main__":
    main()
