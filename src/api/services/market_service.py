"""Market data loading: EUA prices, futures, sell offers, auctions.

All paths are pathlib-based so the service works from the repo root.

The auction calendar and OTC sell-offers are MOCK/illustrative. Their real EEX
volumes and cadence are preserved, but the static dates in the JSON files were a
fixed early-June-2026 window that is now in the past. To avoid presenting expired
offers as actionable (and to avoid an empty demo), this module rolls the whole
set forward relative to *today* when it has gone stale, preserving relative
spacing, and tags each row ``illustrative_dates: true`` with a provenance note so
the frontend can badge it honestly. Wire a real EEX feed to replace this.
"""

import csv
import json
from datetime import date, datetime, timedelta
from typing import Optional

from src.api.services import MOCK_DIR, RAW_DIR

_EUA_PRICES_FILE = RAW_DIR / "eua_prices_monthly.json"
_FUTURES_FILE = RAW_DIR / "carbon_emission_futures_data.csv"
_SELL_OFFERS_FILE = MOCK_DIR / "sell_offers.json"
_AUCTIONS_FILE = MOCK_DIR / "auction_calendar.json"

_ANCHOR_OFFSET_DAYS = 2  # earliest stale entry is rolled to today + this many days
_DATES_NOTE = (
    "Illustrative: dates shifted to an upcoming demo window; volumes and cadence "
    "are the real EEX 2026 figures. Replace with a live EEX feed for production."
)


def _load_json(path) -> object:
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}")
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def get_eua_prices() -> dict:
    """EUA price history as a chart-friendly, chronologically sorted array."""
    raw: dict = _load_json(_EUA_PRICES_FILE)
    data = [
        {"date": d, "price": raw[d]}
        for d in sorted(raw.keys())
    ]
    return {"data": data}


def get_futures(limit: int = 500) -> dict:
    """Carbon futures rows from CSV. limit=0 returns all rows."""
    if not _FUTURES_FILE.exists():
        raise FileNotFoundError(f"Futures CSV not found: {_FUTURES_FILE}")

    rows: list[dict] = []
    with _FUTURES_FILE.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(dict(row))

    selected = rows if limit == 0 else rows[:limit]
    return {
        "limit": limit,
        "returned": len(selected),
        "data": selected,
    }


def get_sell_offers(include_expired: bool = False) -> list[dict]:
    """Mock OTC seller offers, rolled to an upcoming window if stale.

    By default only currently-valid offers are returned (valid_until > now), so
    expired counterparties are never presented as actionable.
    """
    offers = _load_json(_SELL_OFFERS_FILE)
    if not isinstance(offers, list):
        return []
    offers = _roll_offers_forward(offers)
    if include_expired:
        return offers
    now = datetime.now()
    return [o for o in offers if _offer_valid_until(o) is None or _offer_valid_until(o) > now]


def get_auctions(include_past: bool = False) -> list[dict]:
    """Mock EEX auctions, rolled to an upcoming window if stale.

    By default only auctions on/after today are returned, sorted by date.
    """
    auctions = _load_json(_AUCTIONS_FILE)
    if not isinstance(auctions, list):
        return []
    auctions = _roll_auctions_forward(auctions)
    today = datetime.now().date()
    if not include_past:
        auctions = [a for a in auctions if _auction_date(a) is not None and _auction_date(a) >= today]
    return sorted(auctions, key=lambda a: _auction_date(a) or date.max)


def get_next_auction(today: Optional[date] = None) -> dict:
    """Nearest upcoming auction. Returns an explicit null sentinel (never a past
    row) when no upcoming auction exists."""
    if today is None:
        today = datetime.now().date()
    upcoming = [a for a in get_auctions(include_past=False) if _auction_date(a) and _auction_date(a) >= today]
    if upcoming:
        return upcoming[0]
    return {"auction": None, "note": "No upcoming auction available."}


# ── date helpers ─────────────────────────────────────────────────────────

def _auction_date(a: dict) -> Optional[date]:
    raw = a.get("auction_date")
    if not raw:
        return None
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _offer_valid_until(o: dict) -> Optional[datetime]:
    raw = o.get("valid_until")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw))
    except ValueError:
        return None


def _roll_auctions_forward(auctions: list[dict]) -> list[dict]:
    dates = [d for d in (_auction_date(a) for a in auctions) if d is not None]
    if not dates:
        return auctions
    earliest, today = min(dates), datetime.now().date()
    if earliest >= today:
        return auctions  # already upcoming — leave real dates intact
    delta = (today + timedelta(days=_ANCHOR_OFFSET_DAYS)) - earliest
    out = []
    for a in auctions:
        ad = _auction_date(a)
        if ad is None:
            out.append(a)
            continue
        out.append({**a, "auction_date": (ad + delta).isoformat(),
                    "illustrative_dates": True, "dates_note": _DATES_NOTE})
    return out


def _roll_offers_forward(offers: list[dict]) -> list[dict]:
    times = [t for t in (_offer_valid_until(o) for o in offers) if t is not None]
    if not times:
        return offers
    earliest, now = min(times), datetime.now()
    if earliest >= now:
        return offers
    delta = (now + timedelta(days=_ANCHOR_OFFSET_DAYS)) - earliest
    out = []
    for o in offers:
        vu = _offer_valid_until(o)
        if vu is None:
            out.append(o)
            continue
        out.append({**o, "valid_until": (vu + delta).isoformat(),
                    "illustrative_dates": True, "dates_note": _DATES_NOTE})
    return out
