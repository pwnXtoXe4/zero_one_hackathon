"""API authentication.

A single bearer token (``CARBONEDGE_API_KEY``) gates every endpoint except
``/health`` and ``/``. When the key is unset the dependency is a no-op so local
dev stays frictionless — but ``main.py`` logs a loud startup warning in that case
and it MUST be set in any deployed environment.
"""

from __future__ import annotations

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.api.config import get_settings

_bearer = HTTPBearer(auto_error=False, description="CARBONEDGE_API_KEY bearer token")


def require_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    settings = get_settings()
    if not settings.auth_enabled:
        return  # auth disabled (local dev) — startup warning already emitted
    presented = credentials.credentials if credentials else ""
    # constant-time compare to avoid leaking the key via timing
    if not presented or not hmac.compare_digest(presented, settings.api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
