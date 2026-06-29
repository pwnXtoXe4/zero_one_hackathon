# ─────────────────────────────────────────────────────────────────────────────
# CarbonEdge backend — production image for the FastAPI service.
#
# Build context is the repo root. The big `data/` runtime files ARE shipped in
# the image (the decision engine reads them at request time — see .dockerignore
# for exactly which paths are kept vs. excluded). Secrets are NEVER baked in;
# they arrive at runtime via env (`docker run --env-file .env ...` or compose).
#
# Build:  docker build -t carbonedge-backend .
# Run:    docker run --env-file .env -p 8000:8000 carbonedge-backend
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: builder ─────────────────────────────────────────────────────────
# Compile wheels in a throwaway stage so the final image carries no build
# toolchain. numpy/scipy/pandas ship manylinux wheels for cp311, so this mostly
# just warms the wheel cache; build-essential is here as a safety net for any
# sdist-only transitive dep (e.g. an unpinned package without a slim wheel).
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Build deps only — not copied into the runtime stage.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Resolve deps first (better layer caching): requirements.txt rarely changes
# relative to source, so this layer is reused across most code edits.
# pyproject.toml reads its dependencies dynamically from requirements.txt.
COPY requirements.txt ./
RUN pip wheel --wheel-dir=/wheels -r requirements.txt


# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# - PYTHONUNBUFFERED: logs flush immediately (no lost output on crash)
# - PYTHONDONTWRITEBYTECODE: no .pyc clutter in the read-only-ish image
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# curl is used by the container HEALTHCHECK below to hit /health.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user — the app never needs root, and the engine only writes inside
# /app (regenerable PSY cache under /app/data/psy_critical_cache), which this
# user owns.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# Install the pre-built wheels from the builder stage (no compiler in this image).
COPY --from=builder /wheels /wheels
COPY requirements.txt ./
RUN pip install --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

# Copy the application source + runtime data. Everything excluded by
# .dockerignore (venv/, node_modules/, .git/, .env, psy_critical_cache/, …)
# is omitted from the context, so this stays lean despite the broad COPY.
COPY . /app

# Editable install so `from src...` and `from carbonedge...` resolve regardless
# of the process CWD (matches the project's documented `pip install -e .`).
# Deps are already satisfied above; --no-deps keeps this from re-resolving them.
RUN pip install --no-deps -e .

# Hand the whole tree to the non-root user (covers the writable PSY cache dir)
# and drop privileges.
RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Liveness probe — hits the unauthenticated /health route. start-period gives
# the interpreter + first import (numpy/scipy/pandas) time to warm up.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

# No --reload in production. 0.0.0.0 so the port is reachable from outside the
# container. Override workers/host/port at runtime if needed.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
