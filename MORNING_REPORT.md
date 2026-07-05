# MORNING REPORT — Prediction Moonshot, overnight run 2026-07-05

**Branch `prediction-moonshot` · one honest page.** Every number below is walk-forward, real-data-only, registered in `EXPERIMENTS.md` (88-row multiple-testing ledger, Benjamini-Hochberg q=0.10) and reproduced from fresh code by three adversarial skeptic passes (V-E1, V-iter2, V-iter3 — final pass: **0 failed checks**).

## Verdict per target

| Target | Verdict | The number that decided it |
|---|---|---|
| **T1 — price returns / direction / bands (WHEN)** | **FAIL** | 33 classical + foundation-model legs, **zero** G2+G3 passes; best challenger (Chronos-2, h=21) CRPS ratio 0.975 vs naive RW bands, p=0.204. Nothing beats `rw_drift_log`. |
| **T2 — volatility (sizing input)** | **FAIL** vs the binding baseline | 12 model×horizon pairs vs EWMA(0.94): **min p = 0.224**. (GARCH beats roll21 — a straw man.) EWMA(0.94) is the production vol filter. |
| **T3 — regime / bubble (WHEN pause)** | **PASS (corrected framing)** | Brier −18.6% vs expanding base rate, **p=2.45e-3** (E6a, survives BH). Correction: ~half is pure recency; PSY-vs-rolling-base p=0.14 ⇒ ship as recency base rate + RED persistence latch, **not** bubble early-warning. Window-level value untested (latch fired 0/23). |
| **T4 — auction vs secondary (WHERE)** | **PASS** — the night's strongest claim | roll20 discount forecast −7.9% MAE vs zero, **p=5.7e-5** (837 OOS auctions); avoidance rule **+0.264 EUR/t vs always-auction, p=2.2e-16**, robust in every fee/carry cell. |
| **T5 — deficit bands (WHAT volume)** | **PASS** | **cov80 = 0.802, cov90 = 0.904** pooled over 95,260 real EUTL installation-years, every year in-band; empirical-ratio bands beat Gaussian **−42.6% CRPS, p=2.9e-9**. |
| **T6 — composed decision quality (the product)** | **FAIL G5(a) / PASS G5(b)** | Every composed arm loses to buy-now-100%: −0.18 to −0.44 EUR/t, **win 0/23, p ≥ 0.85**; CVaR95 never worsens. Expected and honest: no WHEN skill exists to compose. |

## The 4 claimable results (skeptic-corrected framings)

1. **E1a — the auction discount is forecastable by its own rolling mean.** roll20 MAE 1.324 vs zero-prediction 1.438 (−7.9%), p=5.7e-5, 837 OOS auctions 2022-07..2026-05. Every feature model (ridge, LightGBM, QuantReg) is *worse than predicting zero*. Caveat: episodic — 2023 and 2024 individually ≈ 0% skill.
2. **E1g/E8a/E8b — auction-AVOIDANCE overlay (not alpha vs secondary).** Under **real 3M-Euribor carry** (realized Euribor−DFR spread −0.8 bp — the feared +50 bp stress never existed): +0.106 EUR/t vs always-secondary (p=4.0e-5) — **conservative cell: at fee 0.20 EUR/t this drops to +0.025, n.s. (p=0.170)** — and **+0.264 EUR/t vs always-auction (p=2.2e-16), growing with fee**. The robust, shippable claim is "which auctions to skip." Window-level (n=41, hardening cost semantics): the overlay never worsens CVaR95; the corrected decomposition shows **6/41** windows deviate from buy-now by schedule and eat the timing drag (−0.61 EUR/t), while on the **35 pure-SPOT windows the overlay alone is +0.18 EUR/t, win 0.60**.
3. **E1f — auction event probability.** P(discount < −0.1%) beats the expanding base rate on Brier by −7.2%, p=6.7e-3 — an isolated but BH-surviving probabilistic gate for the same rule.
4. **E6a — regime overlay as recency + persistence.** Conditional P(explosive episode within 21d) beats the expanding base rate −18.6%, p=2.45e-3 (265 folds). Corrected content: a rolling-504d base rate captures ~half of it; the PSY flag adds proven value only as an episode-persistence latch (flagged n=3, all persisted). Ship as band-width modulator + RED latch; never market as bubble prediction.

**Plus, on the WHAT axis (T5, claimable):** T5a calibration gate, T5d empirical-vs-Gaussian band shape (−42.6%), T5e size-conditional quantiles (−4.8%, shuffle-control-verified) — and the **arithmetic** result T5b: using the *published* free-allocation schedule is worth −7.0% MAE for free (it is law, not statistics).

## The headline negative finding

**No forecaster in the comparison set beats naive-plus-calibration on EUA prices.** Receipts, all on identical walk-forward folds through `moonshot/eval.py`:

- **Sybilion (the commercial API this platform was built around): FAIL.** Pooled CRPS ratio **1.116** vs a seasonal naive with empirical quantiles, DM p=0.791, on the only 4 API-feasible origins (12-month recency wall blocks all historical origins — **n=4, UNDERPOWERED**, but the sign is against it and any pretraining lookahead could only have helped it). Its bands are overconfident (80% band covers 58%). Cost of the audit: EUR 15.83.
- **Chronos-2 (foundation model): FAIL.** Ties the random walk (±2.5%, p ≥ 0.20 everywhere); covariates inert-to-harmful.
- **Classical statistics (AutoARIMA/ETS/Theta, 21 legs): FAIL.** Nothing beats RW-drift Gaussian bands; floor CRPS 0.870/1.880/3.620 at h=1/5/21d.
- **Feature models: FAIL, four independent times.** Ridge/LGBM on auctions, ARIMAX drivers, Chronos covariates, sector trends on emissions — daily energy-driver and cross-sectional features carry no incremental signal anywhere.
- **Conditional vol: FAIL vs EWMA(0.94)** (min p=0.224, 12 pairs).

What *is* winnable — everywhere, on two unrelated data types (prices and emissions) — is **calibrated uncertainty width**: conformal/empirical quantiles beat Gaussian assumptions (E3g/E3h significant but sub-effect-floor on prices; T5d −42.6% on emissions).

## Production recommendation (zero external forecast dependency)

- **Price bands:** `rw_drift_log` + free split-conformal wrap (train-residual quantiles) — calibrated, never worse, no API.
- **Vol input:** EWMA(λ=0.94) on daily log returns.
- **WHERE rule:** participate in an auction iff roll20 carry-adjusted discount forecast < −0.1%; otherwise buy secondary. Data needs: last 20 auction results + prior-day settle + any money-market rate (DFR ≈ Euribor, −0.8 bp realized).
- **WHEN gate:** rolling-504d recency base rate as band-width modulator; PSY flag@cv95 + positive trailing-21d return ⇒ RED latch (pause discretionary buying).
- **WHAT input:** deterministic EUTL arithmetic — `deficit_band(i,T) = ve(i,T−1) × size-bucket empirical ratio quantiles − published fa(i,T)` — calibrated at 80/90% through the 2021 phase break.
- **→ CVaR optimizer** as-is. Architectural caveat (Exp #9 QA): the optimizer is nearly band-feed-insensitive — the feed swap is an honesty upgrade, not a cost saver; future overlays must act on allocation constraints/timing, not sigma.

## What this means for the product

The pivot is confirmed, not refuted: CarbonEdge's value is **decision infrastructure, not prediction** — deterministic compliance arithmetic, honestly calibrated uncertainty bands, venue selection, and CVaR execution, all of which survived adversarial gates while every forecasting claim (including the paid API) died. Drop the Sybilion dependency from the critical path; the in-house naive-plus-calibration stack is statistically indistinguishable or better and costs nothing. Sell "never buy worse than buy-now, skip the expensive auctions, know your deficit band" — and do not sell price prediction, because tonight showed nobody credible can.

## Cost of the night

- **Sybilion: 1,585c = EUR 15.85** (pilot 411c + 3 battery jobs 1,172c + 2c rounding); balance live-confirmed **7,138c**, 4,138c above the hard floor; iteration 3 spent 0c.
- **Compute:** ~11 h wall on one Windows laptop (Python 3.13, CPU-only — including full GARCH refit batteries, Chronos-2 CPU inference, 95k-row EUTL rebuilds, three skeptic re-implementations). No cloud, no GPU.

## Artifacts (repo root: `C:/Users/masho/Documents/TU/Sachen/ZeroOneHackaton/zero_one_hackathon`)

- **Ledger + registrations:** `EXPERIMENTS.md` (full entries, G4 ledger, iteration summaries) · `experiments.jsonl` (24 registered rows) · plan/context: `PREDICTION_MOONSHOT_PLAN.md`, `RESEARCH_INPUTS.md`.
- **Shared eval:** `moonshot/eval.py` (+ `moonshot/test_eval.py`, 48 tests).
- **Experiments** (`moonshot/experiments/`): auctions `exp002_auction_discount.py`, `exp002_econ_priorday.py` (+ `exp002_results_validated.json`, `exp002_econ_priorday.json`) · vol `exp004_vol.py` (+ `exp004_results.json`, `exp004_dm_lag.*`) · classical floor `exp005_classical_floor.py` (+ `exp005_*.json`) · Chronos/conformal `exp006_bands_chronos.py` (+ `exp006_*.json`) · regime `exp007_regime_overlay.py` (+ `exp007_results.json`) · G5-A `exp008_g5a_avoidance.py`, `exp008_dump_plans_hardening.py` (+ `exp008_results.json`, `exp008_hardening_plans.json`) · G5-B/C `exp009_g5bc_overlay_sizing.py` (+ `exp009_results.json`) · T5 `exp010_deficit_bands.py` (+ `exp010_baselines.json`, `exp010_results.json`, `exp010_full_family_bh.json`).
- **Skeptic passes:** `moonshot/experiments/exp002_skeptic.py`, `skeptic_iter2.py`, `skeptic_iter3.py` (+ matching `.json`/logs).
- **Sybilion battery:** `moonshot/sybilion_battery_spec.md`, `sybilion_battery_run.py`, `sybilion_battery_harvest.py`, `sybilion_battery_score.py`, `sybilion_battery_baselines.py`, `sybilion_battery_final_bh.py` (+ `sybilion_battery_scores.json`, `sybilion_battery_baseline_scores.json`, `sybilion_battery_final_bh.json`, `sybilion_battery_spend_log.jsonl`); artifacts `data/moonshot/sybilion_battery/origin_2025-{08,09,10,11}.json`.
- **Data (all REAL, local-only — `/data` gitignored; builders committed):** `data/moonshot/auction_panel.parquet` (`scripts/build_auction_panel.py`) · `data/moonshot/daily_drivers.parquet` (`moonshot/build_daily_drivers.py`) · `data/moonshot/eutl_compliance.parquet` (`moonshot/build_eutl_compliance.py`) · `data/moonshot/auction_discount_dataset.parquet` · `data/moonshot/raw/ecb_euribor3m_monthly.csv` · validated price series `eu_ets_monthly_prices.json` (**`data/raw/eua_prices_monthly.json` is BANNED — up to 25.7% off in 2024**).
- **Hardening cost-semantics worktree** (uncovered-tons charge, mandatory for all G5 economics): `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro` @5d87b56.
