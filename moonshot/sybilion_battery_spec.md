# Sybilion Benchmark Battery — Execution Spec (Task D4, research-only; NO jobs submitted yet)

Date: 2026-07-05 · Author: D4 research agent · Status: READY FOR EXECUTION (Phase 0b)
Purpose: maximum-information live walk-forward judgment of Sybilion (plan §2.4, rule 9) under a
EUR 50–70 cap, via series truncation on the REAL monthly EUA history.

---

## 1. Verified account & API facts (probed live 2026-07-05)

| Fact | Value | Source |
|---|---|---|
| Balance | **8,723 cents (EUR 87.23)**, single tranche expiring 2026-09-13 | `GET https://api.sybilion.dev/api/v1/me` |
| Tier | 2 → **max_concurrent_jobs = 10**, general_rpm = 600, sync_billed_rpm = 150 | `GET /api/v1/tiers` |
| Hard stop (iron rule) | never submit if balance < **3,000c**; safety floor used here: 3,200c | mission rules |
| **Battery spend cap** | **5,500c (EUR 55)** → worst-case end balance 3,223c ≥ floor | 8,723 − 5,500 |
| Host | `api.sybilion.dev` via `sybilion` SDK (`Client(token=...)`). `sybilion.dev/api/v1/me` returns 403 — always use the `api.` host. NEVER `mcp.sybilion.dev`. | probed |
| Token | `SYBILION_API_TOKEN` in `.env` (repo root) | `.env` |

### Observed per-job costs (all 7 historical account jobs, `GET /api/v1/usage` + `/api/v1/jobs`)

| Config (reconstructed) | Cost | Settle time |
|---|---|---|
| 134-pt monthly EUA, `backtest: true`, 5 keywords (`forecast_job/input.json`) ×3 | **382–386c** | ~12–13 min |
| Truncated-series jobs from the June-29 live-accuracy test ×4 | **50, 45, 15, 12c** | 96s, 85s, 26s, 20s |

Cost ≈ 0.5c/credit and tracks compute wall-time (~30c/min). The 13-min/386c jobs carried
`backtest: true` (server-side rolling backtest over the full series) — that artifact is
**not needed** (we score externally with `moonshot/eval.py`), so the battery runs
`backtest: false`, the single biggest cost lever. The declining 50→45→15→12c pattern within
the sequential cheap batch suggests server-side caching of external-signal retrieval for
overlapping series/keywords — the pilot (§5) measures this before we commit.

---

## 2. Job configuration

### 2.1 EUA price battery (primary — the rule-9 verdict)

Input series: **`eu_ets_monthly_prices.json` (repo root)** — 134 monthly closes,
2015-04-01..2026-05-01. Provenance: REAL, validated in Exp #0 (cross-checked vs the real
futures CSV, median |rel diff| 3.6%). NOT `data/raw/eua_prices_monthly.json` (only 67 pts from 2021).

Request body per origin (identical to the production request `forecast_job/input.json`
except `backtest`; truncation = keep all points with date ≤ origin):

```json
{
  "pipeline_version": "v1",
  "frequency": "monthly",
  "soft_horizon": 6,
  "hard_horizon": null,
  "backtest": false,
  "recency_factor": 0.6,
  "strictly_positive": false,
  "filters": {"limit": 1000},
  "timeseries_metadata": {
    "title": "EU ETS Carbon Allowance Monthly Price",
    "description": "Monthly closing price of EU ETS carbon allowances (EUA) traded on ICE, in EUR per metric ton CO2. Reflects regulatory tightening, energy market dynamics, and industrial activity in the European Union.",
    "keywords": ["EU ETS reform", "Fit for 55", "carbon border tax", "energy crisis", "industrial production"]
  },
  "timeseries": { "<YYYY-MM-01>": <float>, ... }
}
```

Verified response shape (production artifact `forecast_job/forecast.json`): exactly 6 forecast
months, **19 quantiles p05–p95** per month. `soft_horizon: 6` suffices; do not switch to
`hard_horizon` (keeps the battery identical to the production config being judged).

### 2.2 Origin list — 21 origins (EXACT)

Origin = last month included in the truncated input; forecast months = origin+1..origin+6;
all realized values must exist (series ends 2026-05) → last admissible origin 2025-11.
Quarterly grid 2021-01..2025-10 (20) + freshest full-realization origin 2025-11 (1):

```
2021-01  2021-04  2021-07  2021-10
2022-01  2022-04  2022-07  2022-10
2023-01  2023-04  2023-07  2023-10
2024-01  2024-04  2024-07  2024-10
2025-01  2025-04  2025-07  2025-10  2025-11
```

Train lengths 70..128 months — all ≥ monthly-protocol min_train 60. Eval points:
21 origins × 6 horizons = **126 pointwise monthly scores** (G2 needs ≥ 40) spanning
2021-02..2026-05; per-origin mean-CRPS series (n=21) for DM with HAC lag ≥ 6
(adjacent origins overlap 3 of 6 forecast months — Newey-West handles it; `moonshot/eval.py`
`diebold_mariano` truncation lag override).

### 2.3 Emissions battery (secondary — only if budget ladder §6 allows)

Candidate REAL series (`data/raw/*.csv`, 61 monthly pts each, 2021-01..2026-01; marked
"echt" in the CLAUDE.md data audit), ranked by information content:

| Series | CV | median MoM | verdict |
|---|---|---|---|
| `medium_cement_deuna.csv` | 0.397 | 0.217 | in |
| `large_cement_lengerich.csv` | 0.303 | 0.131 | in |
| `large_steel_salzgitter.csv` | 0.129 | 0.066 | in |
| nordzucker / uxheim / adolf | ≤0.125 | ≤0.037 | near-flat, skip |

**Provenance gate (blocking, zero-cost, iron rule 1):** before submitting, cross-check each
chosen CSV's calendar-year sums against EUTL verified emissions for that installation
(tolerance ±15%; Salzgitter Flachstahl ≈ 8 Mt/yr is the anchor: monthly mean 691kt × 12 ≈ 8.3 Mt ✓
plausible). Any series that cannot be tied to EUTL → drop it; if none verify → **drop the whole
emissions leg** (an experiment on unverified data is auto-FAIL, so we do not spend on it).

Origins per series (4): `2024-01, 2024-07, 2025-01, 2025-07` (train 37/43/49/55 months —
**below** the monthly min_train 60; log as protocol deviation, leg is exploratory, not part of
the rule-9 verdict). 3 series × 4 origins = **12 jobs**. Config as §2.1 but
`strictly_positive: true` and sector keywords: cement → the `HB_KEYWORDS` list in
`scripts/finish_forecasts.py` (first 5); steel → `["steel production", "blast furnace utilization",
"EU industrial output", "energy prices", "EU ETS compliance"]`.

---

## 3. Baselines FIRST (iron rule 3 — computed before any submission, zero API cost)

On the **identical** 21 truncations, via `moonshot/eval.py` only:

1. **RW-with-drift Gaussian bands** — drift & σ from the truncated history, bands σ·√h, evaluated at the same 19 quantile levels.
2. **Seasonal naive (m=12)** with empirical residual quantiles from the training window.
3. **GARCH(1,1)-band RW** — `arch` package on monthly log-returns, simulated h-step quantiles.

Metrics per origin & horizon: `crps_quantile` (19 levels), `pinball_loss` at p10/p50/p90,
`mase` on p50, `band_coverage` (80%: q10–q90 target [72%, 88%]).
Baseline script + scores committed **before** the first Sybilion job is submitted.

---

## 4. Submission batching & polling

- **Concurrency 5** (half the tier-2 limit of 10 — headroom for retries/other users). Submit
  via SDK `Client.submit_forecast(ForecastRequestV1.from_dict(body))` directly — NOT
  `src/sybilion/client.py::submit_and_wait` (sequential-only, and its `data/prepared` cache
  must not be polluted; battery artifacts go to `data/moonshot/sybilion_battery/`).
- **Batches:** B0 pilot (2 jobs, §5) → B1..B4 = remaining 19 EUA origins (5/5/5/4) →
  B5..B7 = emissions 12 jobs (4/4/4), conditional on §6.
- **Polling:** per job `wait_forecast(job_id, poll_s=15, timeout_s=1800)` in a 5-thread pool
  (≤20 rpm ≪ 600 rpm limit). On timeout: one final 600s resume sweep at battery end; a
  timed-out job is NEVER resubmitted (it still bills when it settles server-side).
- **Artifacts per settled job:** fetch `forecast.json` only (skip `external_signals.json` /
  backtest artifacts — not needed for scoring). Store
  `data/moonshot/sybilion_battery/{eua|emissions/<series>}/<origin>/forecast.json` +
  `job.json` (job_id, submitted_at, settled_at, eur_cents from `/api/v1/usage` matched on
  `async_job_id`). Append every event to `spend_log.jsonl`.
- **Spend check:** `GET /api/v1/me` before every submission batch and after every settled
  batch. Score each batch as it settles (rule 6: metrics accrue per batch, never >90 min
  without a metric).
- **Submit errors** (429/409/5xx): back off 30 s, ≤3 retries, then halve concurrency to 2;
  if still failing, abort condition A3.

## 5. Pilot (batch B0) — measures cost before committing

- **Job A:** origin **2025-10** (127 pts — near-max series length; upper-bounds length-driven cost).
- **Job B:** origin **2021-01** (70 pts — min length), submitted only AFTER A settles →
  isolates the suspected signal-retrieval cache effect AND the length effect in one job.
- Both are real battery origins — no wasted spend. Validate: 6 months, 19 monotone quantiles,
  finite values. Score both vs baselines immediately (first metric ≤ ~20 min in).
- If cache effect is large (B ≪ A), prefer batches of 3 with staggered submits over 5-parallel.

## 6. Budget ladder (decide from pilot `c_max` = max(cost_A, cost_B))

| Pilot outcome | Plan | Worst-case projected spend |
|---|---|---|
| c_max ≤ 60c | Full battery: 21 EUA + 12 emissions (33 jobs) | ≤ 1,980c (~EUR 20) |
| 60 < c_max ≤ 150c | 21 EUA; then emissions only if spent + 12·c_avg ≤ 5,500c (else cut to 2 series × 3 origins) | ≤ ~4,950c |
| 150 < c_max ≤ 300c | EUA only. 21 origins if 21·c_avg ≤ 5,500c, else prune to 16-origin grid (step-4: 2021-01, 2021-05, 2021-09, … 2025-09, + 2025-11) | ≤ 4,800c |
| 300 < c_max ≤ 450c | 12-origin minimum grid: 2021-01, 2021-07, 2022-01, 2022-07, 2023-01, 2023-07, 2024-01, 2024-07, 2025-01, 2025-07, 2025-10, 2025-11. No emissions. | ≤ 5,400c |
| c_max > 450c | ABORT battery as designed; report: minimum informative battery (12 origins) does not fit EUR 55. Options: n = floor(5,500/c_max) origins with low-power flag, or seek owner approval. | — |

Mid-scenario expectation (cheap-regime evidence, 12–50c): 33 jobs ≈ **EUR 7–17**, total wall
time **25–45 min**. Worst permitted: EUR 54, ~2 h.

## 7. Abort conditions (checked continuously)

- **A1 — balance:** projected balance after next batch < 3,200c → stop submitting (hard rule 3,000c).
- **A2 — cap:** cumulative battery spend would exceed 5,500c → stop, score what settled.
- **A3 — stability:** 3 consecutive job failures/errors → stop, investigate before any resubmit.
- **A4 — shape:** a job returns ≠ 6 months or < 19 quantiles → pause batch; if ≥ p10/p50/p90 present, continue scoring on available levels and log deviation; else abort.
- **A5 — wall time:** > 2 h total → final poll sweep, score settled jobs only.
- **Verdict floor:** ≥ 12 scored EUA origins → verdict valid; 8–11 → verdict flagged LOW POWER; < 8 → status INCONCLUSIVE—BUDGET (not FAIL).

## 8. Scoring & verdict protocol (rule 9 / G2)

- Sybilion vs the **best** of the 3 naive band baselines on identical origins:
  PASS requires CRPS ratio < 0.98 **and** one-sided DM (HLN, HAC lag ≥ 6) p < 0.05 on
  per-origin mean CRPS (n = 21); report pinball p10/p50/p90, MASE(p50) vs RW, and 80% band
  coverage ∈ [72%, 88%] as supporting evidence. All raw p-values → G4 ledger → BH q=0.10.
- **Contamination caveat (must accompany any PASS):** truncation cannot prevent lookahead
  through (a) Sybilion's external-signal retrieval index, which may not be point-in-time for
  2021–2024 origins, and (b) any pretrained components that have seen the realized 2021–2026
  EUA path. The fixed keyword set ("energy crisis") is itself mild hindsight for 2021 origins.
  → A **PASS is an upper bound on live skill**; a **FAIL is conclusive** (if it can't beat
  naive bands even with potential lookahead, it's dropped).
- Log as **Exp #1 — sybilion-battery** in `EXPERIMENTS.md` with the full table + spend audit.

## 9. Execution checklist (for the D-battery execution agent)

1. Compute & commit baselines on all 21 truncations (§3). No API calls.
2. Run emissions provenance gate (§2.3). Decide leg in/out.
3. `GET /me` → confirm ≥ 8,700c. Submit pilot B0 (§5), score, pick ladder row (§6).
4. Batches B1..B4 (B5..B7 if emissions in), 5-concurrent, poll 15 s, spend check between batches, abort conditions §7 armed.
5. Score per batch; DM + coverage at the end; G4 ledger rows; Exp #1 entry; verdict per §8.
6. Commit artifacts (specs, scores, spend_log, manifest) to `prediction-moonshot`. Raw series stay under `data/moonshot/` (gitignored) — commit the scores JSON + manifest.
