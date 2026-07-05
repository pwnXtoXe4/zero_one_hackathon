"""Company data loading and pure-arithmetic position calculations.

No decision logic lives here — only file IO and position math.
"""

import json
from typing import Optional

from src.api.services import MOCK_DIR

_COMPANIES_FILE = MOCK_DIR / "companies.json"


def load_companies() -> list[dict]:
    """Load all companies from data/mock/companies.json."""
    if not _COMPANIES_FILE.exists():
        raise FileNotFoundError(f"Mock companies file not found: {_COMPANIES_FILE}")
    with _COMPANIES_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def get_company(company_id: str) -> Optional[dict]:
    """Return a single company by id, or None if not found."""
    for company in load_companies():
        if company.get("id") == company_id:
            return company
    return None


def compute_position(company: dict) -> dict:
    """Pure arithmetic position summary (LONG/SHORT). Not decision logic.

    ``required_allowances`` uses the LIVE forecast annual emissions
    (``annual_emissions_p50`` from emissions_service — the same source the
    /companies/{id}/emissions-outlook endpoint reports), falling back to the
    static ``forecast_emissions`` field when no forecast outlook is available.
    """
    available = company["free_allocation"] + company["current_allowances"]
    required = _forecast_required_allowances(company)
    net_position = available - required
    return {
        "company_id": company["id"],
        "company": company["name"],
        "required_allowances": required,
        "available_allowances": available,
        "net_position": net_position,
        "status": "LONG" if net_position >= 0 else "SHORT",
    }


def _forecast_required_allowances(company: dict) -> float:
    """Forecast annual emissions for the position, with a static fallback.

    Prefers ``annual_emissions_p50`` from emissions_service.emissions_outlook
    (Climate TRACE actuals + Sybilion forward forecast). Falls back to the
    static ``forecast_emissions`` field if the outlook is missing, errors, or
    returns a non-positive p50 (e.g. company has no history file).

    Imported lazily inside the function to avoid an import cycle:
    emissions_service imports company_service at module top.
    """
    static_required = company["forecast_emissions"]
    try:
        from src.api.services import emissions_service  # lazy: breaks import cycle

        outlook = emissions_service.emissions_outlook(company["id"])
        if outlook:
            annual_p50 = outlook.get("annual_emissions_p50")
            if annual_p50 and annual_p50 > 0:
                return annual_p50
    except Exception:  # noqa: BLE001 — never let outlook failure break position math
        pass
    return static_required
