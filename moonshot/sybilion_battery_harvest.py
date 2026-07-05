"""Sybilion battery — harvest settled jobs whose runner died before artifact fetch.

Reads the spend log for job_submitted events without a matching job_settled,
polls each job once (or until settled with --wait), fetches the artifact and
writes data/moonshot/sybilion_battery/origin_<origin>.json in the exact runner
format, appending job_settled events to the spend log.

Usage:
    python moonshot/sybilion_battery_harvest.py [--wait SECONDS]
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

from moonshot.sybilion_battery_run import (  # noqa: E402
    OUT_DIR,
    SERIES_PATH,
    SPEND_LOG,
    build_body,
    load_token,
    log_event,
    now_iso,
    validate_artifact,
)

POLL_S = 20


def orphans() -> dict[str, dict]:
    """origin -> job_submitted event with no job_settled and no artifact on disk."""
    submitted: dict[str, dict] = {}
    settled: set[str] = set()
    for line in SPEND_LOG.read_text().splitlines():
        ev = json.loads(line)
        if ev.get("event") == "job_submitted":
            submitted[ev["origin"]] = ev
        elif ev.get("event") == "job_settled":
            settled.add(ev["origin"])
    out = {}
    for origin, ev in submitted.items():
        if origin in settled:
            continue
        if (OUT_DIR / f"origin_{origin}.json").exists():
            continue
        out[origin] = ev
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=int, default=0,
                    help="keep polling up to this many seconds for unsettled jobs")
    args = ap.parse_args()

    orph = orphans()
    if not orph:
        print("no orphaned jobs — nothing to harvest")
        return
    print(f"orphans: { {o: e['job_id'] for o, e in orph.items()} }")

    from sybilion import Client
    client = Client(token=load_token())
    series = json.loads(SERIES_PATH.read_text())

    t0 = time.time()
    pending = dict(orph)
    while pending:
        for origin in sorted(pending):
            ev = pending[origin]
            resp = client.get_forecast(ev["job_id"])
            if not resp.settled:
                print(f"[{now_iso()}] {origin} job {ev['job_id']} not settled yet")
                continue
            status = str(resp.status).lower()
            if status not in ("succeeded", "success", "completed", "settled"):
                log_event({"event": "job_failed", "origin": origin,
                           "job_id": ev["job_id"], "status": status,
                           "error": str(getattr(resp, "pipeline_error", None)),
                           "recovered": True})
                print(f"{origin}: job FAILED server-side (status={status})")
                del pending[origin]
                continue
            raw = client.get_forecast_artifact(ev["job_id"], "forecast.json")
            forecast = json.loads(bytes(raw).decode("utf-8"))
            issues = validate_artifact(forecast, origin)
            body = build_body(origin, series)
            out = {
                "origin": origin,
                "job_id": ev["job_id"],
                "submitted_at": ev.get("ts"),
                "settled_at": now_iso(),
                "eur_cents_final": resp.eur_cents_final,
                "train_len": ev.get("train_len", len(body["timeseries"])),
                "request_config": {k: v for k, v in body.items() if k != "timeseries"},
                "validation_issues": issues,
                "forecast": forecast,
            }
            path = OUT_DIR / f"origin_{origin}.json"
            path.write_text(json.dumps(out, indent=1))
            log_event({"event": "job_settled", "origin": origin, "job_id": ev["job_id"],
                       "eur_cents_final": resp.eur_cents_final,
                       "validation_issues": issues,
                       "artifact": str(path.relative_to(ROOT)),
                       "recovered": True})
            print(f"[{now_iso()}] harvested {origin}: cost={resp.eur_cents_final}c "
                  f"issues={issues}")
            del pending[origin]
        if not pending or time.time() - t0 >= args.wait:
            break
        time.sleep(POLL_S)

    if pending:
        print(f"still unsettled: {sorted(pending)}")

    me = client.me()
    print(f"balance now: {me.available_eur_cents}c")


if __name__ == "__main__":
    main()
