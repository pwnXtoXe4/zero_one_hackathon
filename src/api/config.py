"""Environment-driven settings for the CarbonEdge API.

Centralises `.env` loading and the few knobs that must differ between local dev
and deployment (auth key, CORS allowlist, Sybilion spend cap). Import
``load_env()`` and call it once at process start before anything reads os.environ.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from functools import lru_cache

logger = logging.getLogger("carbonedge.api.config")

_ENV_LOADED = False


def load_env() -> None:
    """Load the repo `.env` into os.environ exactly once.

    Uses python-dotenv when available (searches cwd and parents for `.env`).
    Degrades to a no-op if python-dotenv isn't installed so the app still boots
    — but a startup warning is emitted elsewhere when required vars are missing.
    """
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    try:
        from pathlib import Path

        from dotenv import find_dotenv, load_dotenv

        path = find_dotenv(usecwd=True)
        if not path:
            # Robust to being launched from any cwd (the package is installable):
            # fall back to the .env next to the repo root (src/api/config.py -> repo).
            repo_env = Path(__file__).resolve().parents[2] / ".env"
            if repo_env.exists():
                path = str(repo_env)
        if path:
            load_dotenv(path)
            logger.info("Loaded environment from %s", path)
        else:
            load_dotenv()  # fall back to default search
    except Exception:  # pragma: no cover - python-dotenv missing
        logger.warning(
            "python-dotenv not installed; relying on the process environment only. "
            "`pip install python-dotenv` so the documented .env is honoured."
        )
    _ENV_LOADED = True


def _origins(raw: str) -> list[str]:
    parts = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return parts or ["http://localhost:5173"]


@dataclass(frozen=True)
class Settings:
    api_key: str
    cors_origins: list[str]
    sybilion_daily_submit_cap: int
    sybilion_token: str

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_key)


@lru_cache
def get_settings() -> Settings:
    load_env()
    try:
        cap = int(os.environ.get("SYBILION_DAILY_SUBMIT_CAP", "20"))
    except ValueError:
        cap = 20
    return Settings(
        api_key=os.environ.get("CARBONEDGE_API_KEY", "").strip(),
        cors_origins=_origins(os.environ.get("CORS_ALLOW_ORIGINS", "")),
        sybilion_daily_submit_cap=cap,
        sybilion_token=(
            os.environ.get("SYBILION_API_TOKEN")
            or os.environ.get("SYBILION_API_KEY")
            or ""
        ).strip(),
    )
