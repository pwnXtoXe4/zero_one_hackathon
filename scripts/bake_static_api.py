"""Bake the FastAPI responses into static JSON snapshots for the public build.

Writes frontend/public/api/*.json so the frontend can run fully static (no
backend) on carboncue.at. The api.ts shim maps its GET/POST paths onto these
files when it detects a non-localhost host without VITE_API_BASE.

Baked files (mirroring the live API surface the frontend actually calls):
    api/companies.json                          GET /companies
    api/companies/{id}.json                     GET /companies/{id}
    api/companies/{id}/emissions-outlook.json   GET /companies/{id}/emissions-outlook
    api/market/eua-prices.json                  GET /market/eua-prices
    api/decisions/run/{id}.json                 POST /decisions/run {company_id, forecast_source:"cache"}
    api/meta.json                               bake metadata (baked_at)

NOTE: the audit referenced a /decisions/scenario endpoint; it was removed from
the backend (commit f899122) — the frontend's single POST is /decisions/run
with a fixed body except company_id, so that is what gets baked per company.

Public-bundle sanitization: vendor forecast references are rewritten to the
honest in-house wording (the shipped story makes no price-forecast claims).

Run from the repo root:  python scripts/bake_static_api.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.api.services import (  # noqa: E402
    company_service,
    decision_adapter,
    emissions_service,
    market_service,
)

OUT = REPO / "frontend" / "public" / "api"
BAKED_AT = datetime.now(timezone.utc).isoformat(timespec="seconds")


# ── sanitization (public bundle: no vendor-forecast claims) ──────────

# machine-readable keys first (exact match), then prose.
_SOURCE_MAP = {
    "climate_trace_actuals + sybilion_forecast": "climate_trace_actuals + model_forecast",
    "sybilion": "model_forecast",
}


def _sanitize(obj):
    """Recursively rewrite vendor mentions in string values."""
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, str):
        if obj in _SOURCE_MAP:
            return _SOURCE_MAP[obj]
        s = obj.replace("Sybilion external_signals", "external market signals")
        s = s.replace("Sybilion", "in-house model")
        return s
    return obj


def _default(o):
    """JSON fallback: numpy scalars → python numbers, else str."""
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def _write(rel: str, payload) -> Path:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = _sanitize(payload)
    if isinstance(payload, dict):
        payload = {**payload, "baked_at": BAKED_AT}
    text = json.dumps(payload, ensure_ascii=False, indent=1, default=_default)
    lowered = text.lower()
    if "sybilion" in lowered:
        i = lowered.index("sybilion")
        raise SystemExit(f"FAIL {rel}: unsanitized vendor string near ...{text[max(0, i-60):i+70]}...")
    path.write_text(text, encoding="utf-8")
    return path


# ── bake ─────────────────────────────────────────────────────────────

def main() -> None:
    companies = company_service.load_companies()
    ids = [c["id"] for c in companies]
    if len(ids) != 5:
        raise SystemExit(f"FAIL: expected 5 companies in data/mock/companies.json, got {len(ids)}")
    print(f"Baking snapshots for: {', '.join(ids)}")
    print(f"baked_at = {BAKED_AT}")

    written: list[Path] = []
    written.append(_write("companies.json", companies))
    written.append(_write("market/eua-prices.json", market_service.get_eua_prices()))

    outlooks: dict[str, dict] = {}
    runs: dict[str, dict] = {}
    for cid in ids:
        company = company_service.get_company(cid)
        outlook = emissions_service.emissions_outlook(cid)
        if not outlook or not outlook.get("months"):
            raise SystemExit(f"FAIL: empty emissions outlook for {cid}")
        run = decision_adapter.run_decision(cid, "cache")
        if run.get("status") != "ok" or not run.get("engine", {}).get("connected"):
            raise SystemExit(f"FAIL: decision engine not connected for {cid}: {run.get('status')}")
        outlooks[cid] = outlook
        runs[cid] = run
        written.append(_write(f"companies/{cid}.json", company))
        written.append(_write(f"companies/{cid}/emissions-outlook.json", outlook))
        written.append(_write(f"decisions/run/{cid}.json", run))

    written.append(_write("meta.json", {
        "product": "CarbonCue",
        "kind": "static API snapshot",
        "companies": ids,
    }))

    # ── validation ───────────────────────────────────────────────────
    prices = json.loads((OUT / "market/eua-prices.json").read_text(encoding="utf-8"))["data"]
    if len(prices) < 24:
        raise SystemExit(f"FAIL: EUA price history too short ({len(prices)} rows)")

    lc = next(c for c in companies if c["id"] == "lengerich_cement")
    lo = outlooks["lengerich_cement"]
    net_deficit = lo["annual_emissions_p50"] - (lc["free_allocation"] + lc["current_allowances"])
    print(f"Lengerich net deficit (p50 emissions - free - held) = {net_deficit:,.0f} t")
    if not (120_000 <= net_deficit <= 220_000):
        raise SystemExit(f"FAIL: Lengerich net deficit {net_deficit:,.0f} t outside expected ~166k range")

    for cid in ids:
        d = runs[cid].get("decision") or {}
        if not d.get("plan", {}).get("tranches") and d.get("plan", {}).get("side") == "SHORT":
            raise SystemExit(f"FAIL: SHORT company {cid} baked without tranches")
        if not d.get("forecast"):
            raise SystemExit(f"FAIL: no band points baked for {cid}")
        mo = outlooks[cid]
        print(f"  {cid:18s} months={len(mo['months']):2d} plan={d['plan']['action']:6s}"
              f" side={d['plan']['side']:5s} price=€{d['currentPrice']}")

    total = sum(p.stat().st_size for p in written)
    print(f"OK — {len(written)} files, {total / 1024:.0f} KiB → {OUT}")


if __name__ == "__main__":
    main()
