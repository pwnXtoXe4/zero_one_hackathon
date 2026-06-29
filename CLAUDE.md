# CarbonEdge — Project Context for Claude Code

## What This Project Is

CarbonEdge is a 36h hackathon project (Zero One Hackathon). A CO2/EUA procurement intelligence platform that uses the **Sybilion probabilistic forecasting API** to help EU-ETS companies decide when and how to buy carbon certificates.

## Team Roles

| Role | Owner | Status |
|------|-------|--------|
| Backend Infrastructure | Florian Zainzinger | ✅ DONE |
| Decision Engine (carbonedge/) | Florian Zainzinger | ✅ DONE |
| Frontend | Another teammate | ✅ Active development |
| Data (company emissions) | Florian Zainzinger | ✅ 30,864 companies loaded |

## Current Repo State (updated 31.05.2026)

### ✅ Backend (src/api/)

| What | Where |
|------|-------|
| FastAPI app (bearer auth + env CORS allowlist) | `src/api/main.py` |
| Auth dependency (constant-time bearer compare) | `src/api/security.py` |
| Env-driven settings (.env, CORS, spend cap) | `src/api/config.py` |
| Health, companies, position, emissions-outlook routes | `src/api/routes/` |
| Market data routes (prices, futures, offers, auctions) | `src/api/routes/market.py` |
| Forecast routes (template + Sybilion submission) | `src/api/routes/forecasts.py` |
| Decision adapter (runs the live engine; mock contract ONLY on a true ImportError) | `src/api/services/decision_adapter.py` |
| Engine bridge (thin adapter → carbonedge pipeline) | `src/engine/agent.py` |
| Service layer (file loading, CSV parsing, position calc) | `src/api/services/` |
| Sybilion API wrapper (caching + mock fallback) | `src/sybilion/client.py` |

### ✅ Decision Engine (carbonedge/)

| Layer | File | What it does |
|-------|------|-------------|
| Main entry point | `carbonedge/main.py` | CLI: loads data, builds forecast request, runs pipeline |
| Decision agent orchestrator | `carbonedge/decision_agent.py` | Wires all 5 layers → EnhancedDecision with procurement plan |
| Config + Company Profile | `carbonedge/config.py` | COMPANY_PROFILE, EMISSION_SOURCES, MAC_CONFIG |
| Sybilion client wrapper | `carbonedge/sybilion_client.py` | Builds requests, parses responses (real Sybilion format) |
| Mock forecast generator | `carbonedge/sybilion_client.py` | generate_mock_forecast() for testing |
| Output formatter | `carbonedge/output.py` | format_full_decision(), format_adaptive_delta() |
| Regime detector (FOCuS + CUSUM) | `carbonedge/regime_detector.py` | Online changepoint detection for structural breaks |
| MAC Curve builder | `carbonedge/mac_curve.py` | Marginal Abatement Cost curve |
| Budget allocator | `carbonedge/budget_allocator.py` | Distributes reduction budget across options |
| Adaptive scenario shifts | `carbonedge/adaptive.py` | ETS reform, CBAM, energy crash recalculations |
| Fundamental model | `carbonedge/fundamental/` | Cap schedule, MSR model, balance model, driver monitor |
| **Layer 1: Regime Enhancer** | `carbonedge/enhancement/regime_enhancer.py` | GREEN/YELLOW/RED confidence multipliers |
| **Layer 2: EPU Modulator** | `carbonedge/enhancement/epu_modulator.py` | Economic Policy Uncertainty → volatility multiplier |
| **Layer 3: Driver Filter** | `carbonedge/enhancement/driver_filter.py` | Coal/MSCI Energy/Gas ratio → front/back-load bias |
| **Layer 4: Structural Context** | `carbonedge/enhancement/structural_context.py` | Cap-emissions-MSR balance → narrative context |
| **Layer 5: Demand Signal** (NEW) | `carbonedge/enhancement/demand_signal.py` | 30,864 company emissions → demand_pressure (-1..+1) |
| **Company Risk Layer** (NEW) | `carbonedge/enhancement/company_risk.py` | Per-sector/size risk profiles → CVaR lambda override |
| Procurement optimizer (CVaR) | `carbonedge/procurement/optimizer.py` | Monte Carlo + scipy SLSQP → buy plan |
| Ladder rules (fallback) | `carbonedge/procurement/ladder_rules.py` | Heuristic ladder when optimizer fails |
| Tests | `carbonedge/tests/` | test_contracts.py, test_crosshair.py |

### Pipeline Architecture (5 Layers)

```
Sybilion Forecast
       │
       ▼
Layer 1: Regime     → confidence_multiplier (GREEN/YELLOW/RED)
Layer 2: EPU        → volatility_multiplier (NORMAL/ELEVATED/CRISIS)
Layer 3: Driver     → front/back-load bias (-0.3..+0.3)
Layer 4: Structural → narrative context (cap-emissions-MSR balance)
Layer 5: Demand     → demand_pressure (-1..+1) from 30K companies
       │
Company Risk Layer  → risk_lambda override (0.15-0.50 per sector/size)
       │
       ▼
CVaR Optimizer → Procurement Plan (tons × window × EUR)
```

## Data Audit (ehrlich: was ist echt, was ist Mock)

| Element | Status | Quelle |
|---------|:---:|--------|
| EUA-Preishistorie (67 Monate) | 🟢 echt | `data/raw/eua_prices_monthly.json` |
| Carbon Futures (2849 rows, 2015-2026) | 🟢 echt | `data/raw/carbon_emission_futures_data.csv` |
| Carbon Futures monthly mean/median | 🟢 echt | `data/prepared/carbon_futures_monthly_*.json` |
| 30,864 Company Emissions (2021-2026) | 🟢 echt | `data/prepared/all_companies_co2_timeseries.json` (Climate TRACE v5.5, 62MB) |
| 6 Individual Company CSVs | 🟢 echt | `data/raw/*.csv` (Salzgitter, Lengerich, Deuna, Nordzucker, Uxheim, Adolf) |
| Heidelberg Materials Emissions | 🟡 synth. Monatsauflösung | `data/raw/synthetic/heidelberg_materials_monthly_emissions.csv` (echte Firma, monatliche Disaggregation synthetisch) |
| Sybilion Forecast Request Template | 🟢 echt | `data/prepared/eua_forecast_request.json` |
| Backend Companies (5 echte DE-Firmen: salzgitter_steel, lengerich_cement, deuna_cement, nordzucker_food, uxheim_cement) | 🟡 teils echt | `data/mock/companies.json` — Emissionen/Defizit aus Climate-TRACE echt; `free_allocation`/`current_allowances` noch Mock |
| Auction Calendar | 🟡 teils echt | `data/mock/auction_calendar.json` — EEX-Volumen/Kadenz echt; Clearing-Preis & Gebote modelliert (illustrativ), Daten ggf. demo-verschoben |
| Sell Offers (OTC) | 🔴 Mock | `data/mock/sell_offers.json` (illustrative Gegenparteien) |
| Inter-Firmen-Trade-Daten | ⚫ existiert nicht | Nicht öffentlich verfügbar (Union Registry zeigt das nicht) |

## Tech Stack

- **Language:** Python 3.11+
- **Backend:** FastAPI + Uvicorn
- **Decision Engine:** numpy, scipy (for CVaR optimizer)
- **Optional:** pandas, openpyxl (for EPU data), changepoint_online (for FOCuS)
- **Data:** JSON files + CSV (NO database)
- **Forecasting:** Sybilion API (api.sybilion.dev)
- **Auth:** bearer token (`CARBONEDGE_API_KEY`) on all routes except `/health`; env-driven CORS allowlist; optional slowapi rate limiting; Sybilion daily spend cap.
- **Ops:** Dockerfile + docker-compose.yml + GitHub Actions CI (pytest + frontend build + gitleaks). No ORM (file-based data, no DB).

## Sybilion Integration (Critical)

- **Correct API endpoint:** `https://api.sybilion.dev`
- **Auth header:** `Authorization: Bearer <token>`
- **Token env var:** `SYBILION_API_TOKEN`
- **DO NOT use:** `mcp.sybilion.dev` — MCP proxy has user-mapping bugs
- **Account:** `e909b765`, Tier 4. Hackathon grant is now financially DEAD (€0 balance, trial expired 2026-06-13) — live forecasts unavailable until refunded / a fresh funded token is provisioned
- Sybilion liefert volle p05–p95 Quantile (19 pro Monat) — KEIN Aufweiten nötig

## Production Hardening (updated 2026-06-29, branch `hardening-prototype`)

Turning the demo into a real prototype. What changed:

- **Engine IS wired** (the old "Known Gap #1" is obsolete): `src/engine/agent.py` exists; `/decisions/run` and `/decisions/scenario` run the real CVaR pipeline per company. `decision_adapter` now only returns `mock_engine_not_connected` on a true ImportError — a crash *inside* the engine logs + returns HTTP 500 (no longer masked).
- **Layer honesty:** the API surfaces `enhancement.layerStatus` (per layer: `live` / `neutral` / `fallback` / `inactive`). **All five layers now fire in the API path** — regime, EPU, demand, plus structural (real ETS cap schedule + verified-emissions CSV via `_get_fundamental_model`) and driver (seeded from EUA-price proxies — coal≈10% of EUA, gas≈3×coal, energy≈1.5% — until real coal/gas/MSCI-Energy feeds are wired, see `_get_driver_monitor`). A layer still reports `inactive`/`fallback` if its input data is missing at runtime, so the "5-layer" framing remains conditional, never overstated.
- **Euro-number correctness:** FREEZE no longer books the unbought 75% as "savings" (exposes `uncoveredTons`/`deferredLiability`); savings are re-priced against the *unshifted* forecast; "worst case" is the CVaR, not the single max MC path. EPU "CRISIS" is now relative (no longer permanent); the trend guard dampens (not zeroes) DEFER and discloses itself. Look-ahead leakage fixed (demand/risk respect `as_of`).
- **Security:** bearer auth on all routes except `/health` (`CARBONEDGE_API_KEY`), env-driven CORS allowlist (no more `*`), optional slowapi rate limiting, Sybilion daily spend cap + graceful 502, sanitized exception handlers. Secrets quarantined out of the tree + `.gitignore` hardened (see `SECURITY.md`). **Rotate the leaked credentials — see `_QUARANTINE_secrets_rotate_me/`.**
- **Per-company abatement budget:** the flat €2M profile is gone — `_company_budget` now scales the profile's €/tonne intensity (≈€4/t) by each company's own emissions.
- **Runnability:** `pyproject.toml` → `pip install -e .` (imports no longer depend on cwd); `.env` actually loads (python-dotenv); `pytest` runs (20 engine tests pass); `run_carbonedge.py` import fixed. **Dockerfile + docker-compose.yml + `.github/workflows/ci.yml` (pytest + frontend build + gitleaks) now exist.**
- **Companies are 5 real German firms** grounded in Climate-TRACE: `salzgitter_steel`, `lengerich_cement`, `deuna_cement`, `nordzucker_food`, `uxheim_cement` (the old greenchem/alpine_paper/voest_steel are gone). Emissions/deficits are real; `free_allocation`/`current_allowances` are still mock.
- **Exec layer (auctions/OTC/channels) is illustrative** — each row carries `illustrative: true` + `provenance`; the frontend badges them. Only the procurement plan's volumes/costs are engine-derived. Stale mock auction/offer dates roll forward relative to today.
- **Sybilion grant is financially dead** (€0 balance, trial expired 2026-06-13) — live forecasts are unavailable until refunded / a fresh funded token lands in `.env`; otherwise the app serves clearly-labelled cache/synthetic (`forecastMode` = cache/fallback, not "live"). Vendor backtest metrics currently look like placeholders (identical MAE==RMSE across windows) — treat them as unverified.

### Still open (next steps)
1. Swap the EUA-price-proxy driver feed for real coal/gas/MSCI-Energy series so the driver layer is fully independent.
2. Async Sybilion job pattern (202 + job_id) instead of the inline poll.
3. Purge large data files from git history before going public (see `SECURITY.md`).
4. Fix the backtest step-size perf issue: `step=3`/`step=6` runs hit pathological windows and stall; only `step=12` (8 windows, ~5s) is reliable today (see `docs/TESTING.md`).

## How to Run Backend

```bash
pip install -e .            # editable install (preferred — fixes cwd-dependent imports)
# or: pip install -r requirements.txt
cp .env.example .env        # then set SYBILION_API_TOKEN and CARBONEDGE_API_KEY
uvicorn src.api.main:app --reload
# Docs at http://localhost:8000/docs ; protected routes need: Authorization: Bearer <CARBONEDGE_API_KEY>
```

## How to Run Decision Engine (CLI)

```bash
# Without forecast (prepares request for Sybilion):
python -m carbonedge.main

# With forecast artifact:
python -m carbonedge.main --forecast path/to/forecast.json

# With scenario shift:
python -m carbonedge.main --forecast forecast.json --scenario ets_reform

# With external signals + backtest:
python -m carbonedge.main --forecast forecast.json --external-signals signals.json --backtest-metrics backtest.json
```
