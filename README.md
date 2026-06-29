# CarbonEdge — EUA Carbon Procurement Decision Platform

> Decision engine for carbon allowance procurement under EU ETS constraints.
> Combines real Climate-TRACE emissions data, EEX auction calendars, Sybilion
> forecasts, and ETS policy overlays to generate adaptive procurement strategies.

---

## Quick Start

### Prerequisites

- **Python 3.11+** (`python --version`) — required by `pyproject.toml`
- **Node.js 18+** (`node --version`)
- **Sybilion API Token** (optional — without it the app serves clearly-labelled
  cached/synthetic forecasts; the hackathon grant is expired, see notes below)
- **OpenAI API Token** (optional, for keyword LLM integration)

### 1. Set Up Backend

```sh
# Navigate to project root
cd zero_one_hackathon

# Create and activate virtual environment
python -m venv .venv

# Windows (PowerShell / CMD):
.venv\Scripts\activate

# macOS / Linux:
source .venv/bin/activate

# Editable install (preferred — makes both `src` and `carbonedge` importable
# from any working directory; pulls deps from requirements.txt via pyproject.toml)
pip install -e .
# or, dependencies only: pip install -r requirements.txt

# Create .env file
cp .env.example .env
```

Open `.env` and set at least the API key (see `.env.example` for the full contract):
```
CARBONEDGE_API_KEY="..."          # bearer token for all routes except /health.
                                  # Empty = auth disabled (local dev only).
CORS_ALLOW_ORIGINS="http://localhost:5173"   # comma-separated allowlist
SYBILION_API_TOKEN=""             # optional — enables live forecasts
OPENAI_API_TOKEN=""               # optional
```

`.env` is loaded automatically at startup via python-dotenv. See `SECURITY.md`
for the full auth/CORS/secrets posture.

**Start the backend:**
```sh
uvicorn src.api.main:app --reload
```

→ API running on **http://localhost:8000**
→ Interactive docs: **http://localhost:8000/docs**

> When `CARBONEDGE_API_KEY` is set, every route except `/health` and `/` needs an
> `Authorization: Bearer <key>` header. In Swagger, click **Authorize** and paste
> the key. From the shell:
> ```sh
> curl -H "Authorization: Bearer $CARBONEDGE_API_KEY" http://localhost:8000/companies
> ```

> **Docker alternative:** `docker compose up --build` runs the backend image
> (reads secrets from `.env` at runtime; nothing secret is baked in). Add
> `--profile frontend` to also start the Vite dev server in a container.

### 2. Set Up Frontend

> ⚠️ Start in a **new terminal** (backend must keep running).

```sh
cd zero_one_hackathon/frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

→ Frontend running on **http://localhost:5173**

---

## Quick Health Check

| Component | URL | Expected Result |
|---|---|---|
| Backend Health | http://localhost:8000/health | `{"status": "ok"}` |
| API Docs | http://localhost:8000/docs | OpenAPI Swagger UI |
| Frontend | http://localhost:5173 | CarbonEdge Dashboard |

---

## Project Structure

```
zero_one_hackathon/
├── src/
│   ├── api/              # FastAPI backend (main.py = entry point, config/security)
│   └── engine/           # Engine bridge (agent.py) → carbonedge pipeline
├── carbonedge/           # Decision engine (5-layer enhancement + CVaR optimizer)
├── data/                 # JSON/CSV data files (no DB needed!) — top-level, not under src/
├── frontend/             # React + Vite + TypeScript dashboard
│   ├── src/
│   │   ├── components/   # UI components (charts, panels, …)
│   │   ├── data/         # Types, API client, mock data
│   │   └── lib/          # Utilities
│   └── package.json
├── scripts/              # Operational scripts (backtest runner, forecast gen)
├── docs/                 # ARCHITECTURE.md, TESTING.md
├── Dockerfile            # Backend image
├── docker-compose.yml    # Backend + (optional) frontend dev server
├── .github/workflows/    # CI: pytest + frontend build + gitleaks secret scan
├── pyproject.toml        # packaging (pip install -e .) + pytest config
├── .env                  # secrets/config (gitignored — do not commit!)
└── requirements.txt      # Python dependencies
```

See `docs/ARCHITECTURE.md` for the full request flow and `docs/TESTING.md` for
how to run the test suite and the procurement backtest.

---

## Important Notes

- **No database** — all data comes from JSON/CSV files in the top-level `data/` directory
- **Auth:** all routes except `/health` and `/` require `Authorization: Bearer <CARBONEDGE_API_KEY>` (set it in `.env`; empty disables auth for local dev only). CORS is an env allowlist (`CORS_ALLOW_ORIGINS`, never `*`). Optional slowapi rate limiting (120/min) and a Sybilion daily spend cap apply. See `SECURITY.md`.
- **Companies** are 5 real German emitters grounded in Climate-TRACE: `salzgitter_steel`, `lengerich_cement`, `deuna_cement`, `nordzucker_food`, `uxheim_cement`. Their emissions/deficits are real; `free_allocation` / `current_allowances` are still mock.
- **Engine is wired end-to-end** — `/decisions/run` and `/decisions/scenario` run the real carbonedge CVaR pipeline via `src/engine/agent.py` (no mock fallback unless the engine genuinely fails to import).
- **Layer honesty:** the decision response carries `enhancement.layerStatus` (`live` / `neutral` / `fallback` / `inactive`) per enhancement layer, so the UI never claims a layer ran when it didn't. All five layers (regime, EPU, demand, structural, driver) now fire in the API path; driver is seeded from EUA-price proxies until real coal/gas feeds exist.
- **What's engine-derived vs illustrative:** only the procurement plan's volumes/costs come from the engine. Auction / OTC / channel cards are **illustrative** — each row is tagged `illustrative: true` + `provenance`, and the frontend badges them.
- **`forecastMode`** shows `live` (real, this request), `cache` (real but possibly stale), `fallback`, or `mock` (synthetic) — the status badge colours match (green/amber/grey), so the UI never claims "live" for cached/synthetic data.
- **Sybilion grant is financially dead** (€0 balance, trial expired 2026-06-13) — live forecasts are unavailable until the grant is refunded or a fresh token is provisioned. Until then the app serves cache/synthetic forecasts (`forecastMode` ≠ `live`). Base URL is `https://api.sybilion.dev` (NOT `mcp.sybilion.dev`).
- **Restart backend** after changes to Python files (`agent.py`, `emissions_service.py`, …)
- **Frontend** uses Vite HMR — changes reload automatically in the browser

---

## Backend API

All routes except `/health` and `/` require the bearer token when
`CARBONEDGE_API_KEY` is set.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check (open — no auth) |
| GET | `/` | Service banner (open — no auth) |
| GET | `/companies` | All companies |
| GET | `/companies/{id}` | Single company |
| GET | `/companies/{id}/position` | Long/short position |
| GET | `/companies/{id}/emissions-outlook` | Emissions outlook (history + forecast) |
| GET | `/market/eua-prices` | EUA price history (chart format) |
| GET | `/market/futures?limit=500` | Carbon futures |
| GET | `/market/sell-offers` | Illustrative seller offers (OTC) |
| GET | `/market/auctions` | EEX auction calendar (real volumes/cadence) |
| GET | `/market/auctions/next` | Next upcoming auction |
| GET | `/forecasts/request-template` | Sybilion request template |
| POST | `/forecasts/sybilion` | Submit forecast to Sybilion (paid; spend-capped) |
| POST | `/decisions/run` | Run the real decision engine |
| POST | `/decisions/scenario` | Scenario simulation (baseline → shock → diff) |

---

## Architecture Overview

```
┌──────────────┐   ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐
│   Frontend   │──▶│   FastAPI API    │──▶│  Engine bridge   │──▶│  carbonedge      │
│  React+Vite  │◀──│  (src/api/)      │◀──│ (src/engine/     │◀──│  pipeline:       │
└──────────────┘   │  auth · CORS ·   │   │  agent.py)       │   │  5 layers →      │
                   │  routes·services │   │  THIN adapter    │   │  CVaR optimizer  │
                   └────────┬─────────┘   └──────────────────┘   └──────────────────┘
                            │
                  ┌─────────┴──────────┐
                  │   Data Sources     │
                  │  • Climate-TRACE   │
                  │  • EEX Calendar    │
                  │  • Sybilion API    │
                  │  • ETS cap/policy  │
                  └────────────────────┘
```

See `docs/ARCHITECTURE.md` for the full breakdown of layers and what is real vs
illustrative.

### Data Flow

1. **Emissions data** — Climate-TRACE history + Sybilion 6-month forecast (p05–p95 quantiles)
2. **Auction calendar** — Real EEX volumes/cadence (clearing price + bids are model-derived, tagged illustrative)
3. **Price drivers** — Sybilion external signals + ETS policy overlay (MSR, CBAM, cap cut)
4. **Decision engine** — 5 enhancement layers (regime, EPU, demand, structural, driver) + per-sector risk lambda feed a CVaR procurement optimizer that decides WHEN to buy
5. **Scenario shocks** — ETS reform, CBAM, energy crash → adaptive re-route (baseline → shock → diff)

---

## Development

### Restart backend
```sh
# In backend terminal: Ctrl+C, then:
uvicorn src.api.main:app --reload
```

### Check frontend build
```sh
cd frontend
npx tsc --noEmit     # TypeScript type check
npm run build         # Production build
```

### Run tests
```sh
pytest                # Engine test suite (20 tests, config in pyproject.toml)
```

### Run the procurement backtest
```sh
# Walk-forward backtest of the agent vs 5 baselines (Diebold-Mariano stats).
# step=12 → 8 windows, ~5s. NOTE: step=3/6 can stall on pathological windows.
python scripts/run_savings_backtest.py naive 12       # honest out-of-sample floor
python scripts/run_savings_backtest.py oracle 12      # near-perfect-forecast ceiling
```
See `docs/TESTING.md` for the baselines, results, and the honest verdict
(the tool's value comes from forecast skill, not the optimizer).

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `ModuleNotFoundError` | Activate `.venv`, then `pip install -e .` (makes `src` and `carbonedge` importable from any cwd) |
| `401 Unauthorized` | Set `CARBONEDGE_API_KEY` in `.env` and send `Authorization: Bearer <key>` (or leave it empty for local dev) |
| Frontend loads no data | Is backend running? Check `http://localhost:8000/health`. Is your origin in `CORS_ALLOW_ORIGINS`? |
| `forecastMode: mock` / `cache` | No live Sybilion forecast available — the grant is expired (see notes). The app serves cached/synthetic data, clearly labelled |
| Encoding errors (Windows) | Set `PYTHONIOENCODING=utf-8` before running Python scripts |
| Sybilion API timeout | Live forecasts take ~15 min — set timeout to ≥1500s (only relevant once a funded token exists) |
