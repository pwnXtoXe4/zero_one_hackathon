"""Carbon Backend API — FastAPI app.

Run with:
    uvicorn src.api.main:app --reload

Security model (see SECURITY.md):
  * `.env` is loaded at import via src.api.config.load_env().
  * Every route except /health and / requires a bearer token (CARBONEDGE_API_KEY).
  * CORS is an env-driven allowlist (CORS_ALLOW_ORIGINS), never "*".
  * Optional slowapi rate limiting (degrades gracefully if not installed).
  * Exception handlers return static messages and log details server-side
    (no filesystem paths or raw exception text leak to clients).
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.config import get_settings, load_env

# Load .env before anything reads os.environ (e.g. the Sybilion token).
load_env()

from src.api.security import require_api_key  # noqa: E402  (after env load)
from src.api.routes import companies, decisions, forecasts, health, market  # noqa: E402

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("carbonedge.api")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.auth_enabled:
        logger.warning(
            "CARBONEDGE_API_KEY is empty — API authentication is DISABLED (dev mode). "
            "Set it before deploying or every endpoint is public."
        )
    if not settings.sybilion_token:
        logger.warning(
            "SYBILION_API_TOKEN is not set — live forecasts are unavailable; "
            "the API will serve clearly-labelled synthetic/cached forecasts."
        )
    logger.info("CORS allowlist: %s", settings.cors_origins)
    yield


app = FastAPI(title="Carbon Backend API", lifespan=lifespan)

# --- Optional rate limiting (slowapi). Graceful no-op if not installed. ---
try:
    from slowapi import Limiter, _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded
    from slowapi.middleware import SlowAPIMiddleware
    from slowapi.util import get_remote_address

    limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
    logger.info("Rate limiting enabled (slowapi): 120/minute default.")
except Exception:  # pragma: no cover - slowapi optional
    logger.warning("slowapi not installed — rate limiting is DISABLED.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Open endpoints: health probe and the service banner.
app.include_router(health.router)

# Protected endpoints: everything that exposes positions, market data, paid
# forecasts, or decisions requires the bearer token.
_auth = [Depends(require_api_key)]
app.include_router(companies.router, dependencies=_auth)
app.include_router(market.router, dependencies=_auth)
app.include_router(forecasts.router, dependencies=_auth)
app.include_router(decisions.router, dependencies=_auth)


@app.get("/")
def root() -> dict:
    return {"service": "carbon-backend", "docs": "/docs"}


@app.exception_handler(FileNotFoundError)
def _file_not_found_handler(request: Request, exc: FileNotFoundError) -> JSONResponse:
    # Server-data integrity problem — log the detail, tell the client nothing
    # about the filesystem.
    logger.exception("Required data file missing handling %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "A required data file is unavailable. Please try again later."},
    )


@app.exception_handler(ValueError)
def _value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    # ValueError covers both bad client input AND internal parse failures
    # (float()/json.load), so keep it a generic 500 and log the real cause.
    # Routes should raise HTTPException(400) at their own validation boundary.
    logger.exception("Unhandled ValueError handling %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "The request could not be processed."},
    )
