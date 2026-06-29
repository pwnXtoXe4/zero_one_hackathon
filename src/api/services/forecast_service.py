"""Forecast endpoints: request template + Sybilion submission.

Bridges the incoming Sybilion request body to the existing
``src/sybilion/client.py`` wrapper, which expects a pandas Series.
Falls back to a mock response when the SDK or token is unavailable.
"""

import datetime
import json
import logging
import os
from typing import Any

from fastapi import HTTPException

from src.api.config import get_settings
from src.api.services import PREPARED_DIR

logger = logging.getLogger("carbonedge.api.forecast_service")

_REQUEST_TEMPLATE_FILE = PREPARED_DIR / "eua_forecast_request.json"

# Guardrails for the paid Sybilion path. The disk cache cannot bound spend
# because the caller controls the timeseries body (a unique body always misses
# the cache and triggers a paid job), so we cap live submissions per process/day.
_MAX_TIMESERIES_POINTS = 5000
_submit_log: dict[str, Any] = {"date": None, "count": 0}


def get_request_template() -> dict:
    """Return the prepared Sybilion forecast request template as-is."""
    if not _REQUEST_TEMPLATE_FILE.exists():
        raise FileNotFoundError(f"Request template not found: {_REQUEST_TEMPLATE_FILE}")
    with _REQUEST_TEMPLATE_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def _enforce_daily_cap() -> None:
    cap = get_settings().sybilion_daily_submit_cap
    today = datetime.date.today().isoformat()
    if _submit_log["date"] != today:
        _submit_log["date"] = today
        _submit_log["count"] = 0
    if _submit_log["count"] >= cap:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Daily Sybilion submission cap ({cap}) reached. "
                "Use forecast_source=cache/mock or retry tomorrow."
            ),
        )
    _submit_log["count"] += 1


def submit_to_sybilion(body: dict[str, Any]) -> dict:
    """Submit a forecast request to Sybilion via the existing wrapper.

    Returns a clearly-labelled mock response when the SDK/token is unavailable,
    enforces a daily spend cap and request-size cap on the paid path, and maps
    Sybilion failures to structured 502/401 responses instead of an opaque 500.
    """
    token = os.environ.get("SYBILION_API_TOKEN") or os.environ.get("SYBILION_API_KEY")

    try:
        import pandas as pd

        from src.sybilion.client import HAS_SDK, SybilionWrapper
    except ImportError:
        return _mock_response(body, "Sybilion SDK or its dependencies unavailable")

    if not HAS_SDK or not token:
        return _mock_response(body, "Sybilion API token missing or SDK unavailable")

    timeseries = body.get("timeseries")
    if not timeseries:
        raise HTTPException(status_code=400, detail="Request body must include a non-empty 'timeseries' map.")
    if len(timeseries) > _MAX_TIMESERIES_POINTS:
        raise HTTPException(
            status_code=413,
            detail=f"'timeseries' too large ({len(timeseries)} points; max {_MAX_TIMESERIES_POINTS}).",
        )

    try:
        series = pd.Series(
            {pd.Timestamp(k): float(v) for k, v in timeseries.items()}
        ).sort_index()
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="'timeseries' must map ISO dates to numbers.") from exc

    metadata = body.get("timeseries_metadata", {})
    keywords = metadata.get("keywords") or None
    horizon = int(body.get("soft_horizon", 6))

    # Bound paid spend before issuing the (potentially €-costing) live job.
    _enforce_daily_cap()

    wrapper = SybilionWrapper(api_token=token)
    try:
        artifacts = wrapper.submit_and_wait(
            series,
            keywords=keywords,
            horizon=horizon,
            title=metadata.get("title", "Carbon Forecast"),
            description=metadata.get("description", "Monthly carbon market time series"),
        )
    except Exception as exc:  # SDK ApiException / timeout / network — paid feature, be explicit
        msg = str(exc).lower()
        status_code = getattr(exc, "status_code", None) or getattr(exc, "status", None)
        if status_code in (401, 403) or "401" in msg or "403" in msg or "unauthor" in msg or "token" in msg:
            logger.warning("Sybilion auth failure (token invalid/expired): %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Sybilion authentication failed — the API token is invalid or expired.",
            ) from exc
        logger.exception("Sybilion request failed")
        raise HTTPException(status_code=502, detail="Sybilion forecast service is unavailable.") from exc

    return {
        "status": "ok",
        "mode": wrapper.mode,
        "forecast": artifacts.forecast,
        "signals": artifacts.signals,
        "backtest": artifacts.backtest,
    }


def _mock_response(body: dict, message: str) -> dict:
    return {
        "status": "mock",
        "message": message,
        "input": body,
    }
