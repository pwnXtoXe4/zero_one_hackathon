# ─────────────────────────────────────────────────────────────────────────────
# CarbonEdge frontend — production static build served by nginx.
#
# This is the PRODUCTION path (build the SPA, serve static assets). The
# docker-compose `frontend` service is a separate, simpler DEV workflow
# (node:20-alpine running `vite` with the source bind-mounted) and does NOT use
# this Dockerfile.
#
#   Build context is the frontend/ directory:
#     docker build -t carbonedge-frontend ./frontend \
#       --build-arg VITE_API_BASE=https://api.carbonedge.example.com
#     docker run -p 8080:80 carbonedge-frontend
#
# VITE_API_BASE is a BUILD-time value: Vite inlines it into the bundle, so it
# must be supplied at build, not at runtime.
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: build the static bundle ─────────────────────────────────────────
FROM node:20-alpine AS build

WORKDIR /app

# Install deps first for layer caching (only re-runs when the lockfile changes).
COPY package.json package-lock.json ./
RUN npm ci

# Backend URL baked into the bundle. Defaults to localhost for a local build;
# override with --build-arg for a real deployment.
ARG VITE_API_BASE=http://localhost:8000
ENV VITE_API_BASE=${VITE_API_BASE}

COPY . .
# `npm run build` == `tsc -b && vite build` (see package.json) → emits dist/.
RUN npm run build


# ── Stage 2: serve with nginx ────────────────────────────────────────────────
FROM nginx:1.27-alpine AS runtime

# Single-page app: every unknown path must fall back to index.html so client
# side routing works on deep-link / refresh. Written inline to avoid shipping a
# separate config file.
RUN printf '%s\n' \
    'server {' \
    '  listen 80;' \
    '  root /usr/share/nginx/html;' \
    '  index index.html;' \
    '  location / {' \
    '    try_files $uri $uri/ /index.html;' \
    '  }' \
    '}' > /etc/nginx/conf.d/default.conf

COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

# nginx:alpine already runs CMD ["nginx", "-g", "daemon off;"] as its default.
