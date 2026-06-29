# Architecture

A concise map of how a request flows from the browser to the decision and back,
and what in the response is engine-derived vs illustrative.

```
┌──────────────┐   ┌────────────────────────┐   ┌──────────────────┐   ┌──────────────────────────┐
│   Frontend   │──▶│      FastAPI API       │──▶│   Engine bridge  │──▶│   carbonedge pipeline    │
│  React+Vite  │◀──│      (src/api/)        │◀──│  (src/engine/    │◀──│  5 layers + risk lambda  │
│              │   │  auth · CORS · routes  │   │   agent.py)      │   │  → CVaR optimizer        │
└──────────────┘   │  · services            │   │  THIN adapter    │   └──────────────────────────┘
                   └───────────┬────────────┘   └──────────────────┘
                               │
                     ┌─────────┴──────────┐
                     │    Data sources    │
                     │  • Climate-TRACE   │
                     │  • EEX calendar    │
                     │  • Sybilion API    │
                     │  • ETS cap/policy  │
                     └────────────────────┘
```

## 1. Frontend → FastAPI

React + Vite SPA. Talks to the API over HTTP. The decision response carries
honesty signals the UI is required to respect:
- `forecastMode` (`live` / `cache` / `fallback` / `mock`) → badge colour
  (green / amber / grey).
- `enhancement.layerStatus` → which enhancement layers actually ran.
- `illustrative: true` + `provenance` on auction / OTC / channel rows → "demo"
  badges so illustrative numbers are never presented as measured execution data.

## 2. FastAPI layer (`src/api/`)

| Concern | File | Notes |
|---------|------|-------|
| App + middleware wiring | `main.py` | Loads `.env` first; mounts routers; CORS + optional slowapi rate limiting; sanitized exception handlers |
| Auth | `security.py` | Bearer token (`CARBONEDGE_API_KEY`), constant-time compare; no-op when key is empty (local dev) |
| Settings | `config.py` | `.env` via python-dotenv; CORS allowlist; Sybilion daily spend cap |
| Routes | `routes/` | `health`, `companies`, `market`, `forecasts`, `decisions` |
| Services | `services/` | File loading, CSV parsing, position calc, forecast load, market data |
| Decision adapter | `services/decision_adapter.py` | Loads company position + forecast, then hands off to the engine bridge |

Every route except `/health` and `/` requires the bearer token when the key is
set. CORS is an env-driven allowlist, never `*`. See `SECURITY.md`.

The decision adapter is the boundary between the API and the engine. It runs the
**real** engine and only returns the `mock_engine_not_connected` contract on a
genuine `ImportError`. A crash *inside* a running engine is logged and surfaced as
HTTP 500 — never masked as "not connected".

## 3. Engine bridge (`src/engine/agent.py`)

A **thin** adapter that owns no decision logic. It:
1. Loads the EUA price history and parses the Sybilion forecast into the engine's
   `ForecastResult`.
2. Builds the engine inputs — MAC curve, per-company budget, regime monitor
   (warm-started from price history), fundamental model, driver monitor, and
   per-sector/size risk profile.
3. Calls `run_decision_agent(...)` (the real pipeline).
4. Maps the resulting `EnhancedDecision` onto the camelCase view the frontend
   consumes, attaching `layerStatus`, the procurement plan, and the
   illustrative presentation cards.

`CarbonEdgeAgent.run(...)` serves `/decisions/run`; `ScenarioManager.run_scenario(...)`
serves `/decisions/scenario` (baseline → shock → diff).

Two notable bridge behaviours:
- **Per-company budget** (`_company_budget`): scales the profile's €/tonne
  intensity (≈€4/t) by the company's own emissions, instead of a flat €2M.
- **Driver feed** (`_get_driver_monitor`): real coal/gas/MSCI-Energy series are
  not wired yet, so the driver layer is seeded from EUA-price proxies (coal ≈ 10%
  of EUA, gas ≈ 3× coal, energy ≈ 1.5% of EUA) — an honest directional
  approximation, flagged as such.

## 4. carbonedge pipeline (5 layers → CVaR optimizer)

`carbonedge/decision_agent.py` runs five enhancement layers, then a per-sector
risk lambda, then the CVaR procurement optimizer. Each layer reports its status
in `layer_status` (`live` / `neutral` / `fallback` / `inactive`) so the API never
overstates what ran.

| Layer | File | Output | Status in API path |
|-------|------|--------|--------------------|
| Regime | `enhancement/regime_enhancer.py` | GREEN/YELLOW/RED confidence multiplier | live |
| EPU | `enhancement/epu_modulator.py` | volatility multiplier (relative CRISIS) | live |
| Driver | `enhancement/driver_filter.py` | front/back-load bias | live (seeded from EUA-price proxies) |
| Structural | `enhancement/structural_context.py` | cap–emissions–MSR balance narrative | live (real ETS cap + verified emissions) |
| Demand | `enhancement/demand_signal.py` | demand_pressure from ~30k companies | live |
| Risk lambda | `enhancement/company_risk.py` | per-sector/size CVaR lambda override | — |
| **Optimizer** | `procurement/optimizer.py` | buy plan (tons × window × EUR) via Monte-Carlo + SLSQP | — |

A layer falls back to `inactive`/`fallback` if its input data is missing at
runtime (e.g. the fundamental-emissions CSV is absent), keeping the "5-layer"
framing conditional rather than absolute.

The pipeline decides **WHEN to buy** (a CVaR time-window ladder) and **WHY**. It
does NOT model execution channels, auction clearing prices, or OTC counterparties.

## Real vs illustrative

| In the response | Source | Status |
|-----------------|--------|--------|
| Procurement plan volumes & costs | CVaR optimizer | **Engine-derived (real)** |
| Layer reasoning / `layerStatus` | carbonedge pipeline | **Engine-derived (real)** |
| EUA price history | Climate-TRACE / market data | Real |
| Company emissions & deficit | Climate-TRACE (5 German firms) | Real (`free_allocation`/`current_allowances` mock) |
| Auction volumes & cadence | Real EEX figures | Real (clearing price + bids are model-derived) |
| Auction / channel cards (price, fill prob, availability) | Microstructure assumptions | **Illustrative** (`illustrative` + `provenance`) |
| OTC / sell-offer cards | Mock counterparties | **Illustrative** (no public order book exists) |
| Scenario `savingsFromAdapting` | indicative CVaR spread | **Illustrative** (no non-adapting counterfactual computed) |

## Where to look next

- `docs/TESTING.md` — how to run the tests and the procurement backtest, and the
  honest verdict on where the value comes from.
- `SECURITY.md` — auth, CORS, secrets posture, and required human follow-ups.
- `CLAUDE.md` — fuller engineering context and the data audit (real vs mock).
