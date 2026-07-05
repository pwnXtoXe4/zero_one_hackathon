# EXPERIMENTS — Prediction Moonshot Log (append-only)

Branch: `prediction-moonshot` · Started: 2026-07-05 · Rules: PREDICTION_MOONSHOT_PLAN.md §1 · Gates: §4 (G1–G5) · Seed queue: RESEARCH_INPUTS.md §1

Format per entry:
```
## Exp #NNN — <slug>          [status: RUNNING|PASS|FAIL|INCONCLUSIVE|KILLED]
Hypothesis / Target (T1–T6) / Data (provenance!) / Model+config / Baselines
Metrics table / Gates: G1 … G5 / Skeptic verdict / Wall-time / Lesson → next action
```

Multiple-testing ledger (G4): EVERY hypothesis tested tonight gets a row here, including failures. Final claims must survive Benjamini-Hochberg q=0.10 across ALL rows.

| # | Hypothesis | Target | p-value / metric | G-status |
|---|-----------|--------|------------------|----------|
| 0 | Harness repro — published hardening floor/ceiling backtest numbers reproduce | harness integrity (pre-req T1–T6) | exact match (naive spot −2.45%, DM p=8.9e-11 vs published −2.4%, p≈9e-11) | PASS (repro — no new hypothesis, excluded from BH family) |
| D2 | Data infra — daily EUA + driver matrix (no hypothesis tested) | data layer for E2–E5 | n/a — validation only (CO2.L ret-corr 0.961; EUA vs monthly-JSON median dev 5.8%) | DONE (infra — excluded from BH family) |
| D3 | Data infra — real EUTL installation-level compliance panel (no hypothesis tested) | WHAT-volume axis (replaces synthetic Climate-TRACE) | n/a — validation only (EUTL vs EEA aggregate worst rel-dev 0.040%, 22 DE/AT country-years) | DONE (infra — excluded from BH family) |
| E1a | Auction discount forecastable: rolling-20 mean of past carry-adjusted discount beats zero-prediction OOS (MAE, one-sided DM-HLN) | T-auction (E1) | MAE 1.3244 vs zero 1.4384 (−7.9%), p=5.73e-5, 837 OOS folds 2022-07..2026-05 | **PASS** G1/G2/G4 (full entry Exp #2); INCLUDE p=5.73e-5 in BH family · **Skeptic V-E1: CONFIRMED** (independent rebuild exact to 0.0; 2023+ subset p=2.7e-4; but edge is EPISODIC — 2023 and 2024 individually ≈0% skill) |
| E1b | Expanding mean of past discount beats zero-prediction OOS (MAE) | T-auction (E1) | MAE 1.4815 vs 1.4384, p=0.986 | FAIL (worse than zero); raw p in BH family |
| E1c | Ridge on 31 pre-auction features beats zero (and roll20) OOS (MAE) | T-auction (E1) | MAE 1.5005; p(vs 0)=0.746, p(vs r20)=0.973; α∈{0.3,3} both negative-skill | FAIL; raw p in BH family |
| E1d | LightGBM on same 31 features beats zero (and roll20) OOS (MAE) | T-auction (E1) | MAE 1.4447; p(vs 0)=0.570, p(vs r20)=0.99997; leaves∈{7,31} both negative-skill | FAIL; raw p in BH family |
| E1e | Linear QuantReg conditional quantiles beat unconditional empirical quantiles (avg pinball, τ∈{.1,.25,.5,.75,.9}) | T-auction (E1) | pinball 0.5779 vs expanding-q 0.5369 (p=0.935), vs roll20-q 0.4763 (p=0.99995) | FAIL; raw p in BH family |
| E1f | QuantReg event probability P(d<−0.1%) beats expanding base rate (Brier) | T-auction (E1) | Brier 0.2442 vs 0.2633 (−7.2%), p=6.66e-3 | PASS (isolated event-prob signal); INCLUDE p=6.66e-3 in BH family |
| E1g | G5-lite: "bid at auction iff roll20 forecast < −0.1%" beats always-secondary @ prior-day carry-adjusted settle after 0.05 EUR/t fee | T-auction (E1, economic) | +0.1052 EUR/t mean over all 837 OOS auctions (+0.196/participation, part-rate 54%, win 59.5%), p=4.55e-5; vs always-auction p=9.0e-17 | **PASS G5-lite** (marginal vs 2×0.10-EUR/t haircut assumption; full CVaR-window G5 not attempted); INCLUDE p=4.55e-5 in BH family · **Skeptic V-E1: CORRECTED** — number replicates exactly but edge vs always-secondary dies at fee 0.20 (prior-day p=0.18) or +50 bp carry-spread stress (p=0.15); only the edge vs ALWAYS-AUCTION is assumption-robust (p≤1e-15 in all 18 scenarios) |
| E-SYB-pilot | Sybilion battery pilot A (origin 2025-10, train 127 pts, backtest:false) | Sybilion skill upper-bound (battery) | CRPS 4.632 vs best naive (seasonal-m12) 4.523 → ratio 1.024; n=1 origin, NO inference — pilot only, no p-value | PENDING (no BH row — no test statistic at n=1; battery batch 2 decides) |

---

## Infra F2 — shared eval module          [status: DONE]
`moonshot/eval.py` (+ `moonshot/__init__.py`, tests in `moonshot/test_eval.py`, 48 tests green via `python -m pytest moonshot/test_eval.py -q`). No hypothesis tested — no ledger row.
- **Splitters:** expanding-window walk-forward with purge/embargo = h. `daily_splits(n, h)` (min_train=1000, step=5, h∈{1,5,21}), `monthly_splits(n, h)` (min_train=60, step=1, h∈{1,3,6}). Each fold exposes `origin` (last obs known at decision time), `test_index = origin + h`, and `supervised_feature_end = origin − h` (embargoed feature-origin bound for label construction inside train). Folds self-validate via leakage checks at generation time.
- **Metrics** (all smaller-is-better, pointwise output available for DM): `pinball_loss` (matches `utilsforecast.losses.quantile_loss`, cross-checked in tests), `crps_quantile` (quantile-average approx = 2×`mqloss`, converges to analytic Gaussian CRPS within 2e-3 at 199 quantiles), `mase`/`mase_scale` vs seasonal naive (Hyndman-Koehler in-sample scale), `qlike` (Patton 2011 non-negative form, r/f − ln(r/f) − 1), `empirical_coverage` + `band_coverage` for 80% (q10–q90) / 90% (q05–q95) bands.
- **Inference:** `diebold_mariano(loss_a, loss_b, horizon, alternative)` — Newey-West Bartlett HAC with truncation lag h−1 (overridable), Harvey-Leybourne-Newbold small-sample correction with Student-t(T−1) p-values, one-sided alternatives for G3 (`"less"` = model a better). Verified against hand-computed statistics (DM=4.47214→HLN 3.87298, t₃ p=0.03047 on d=[1,2,3,4]). `benjamini_hochberg(pvals, q=0.10)` step-up FDR for the G4 ledger — order-invariant, NaN counts toward m but never rejects, reproduces the BH-1995 Section-5 example (4/15 rejections at q=0.05).
- **Leakage guards:** `assert_features_at_origin`, `assert_no_test_leakage` (h-step embargo), `validate_split`; all raise `LeakageError`. Datetime and integer indices supported.
- Usage rule for tonight: every experiment E1–E7 evaluates through this module; DM runs on pointwise loss series from identical splits; every raw p-value (incl. failures) goes into the G4 table above and through `benjamini_hochberg` at the end.

---

## Exp #0 — harness-repro          [status: PASS]

**Hypothesis:** The published validation-harness baseline numbers (hardening-prototype `docs/TESTING.md` floor/ceiling table) reproduce in the moonshot environment, so the harness can be trusted for every subsequent gate (G1/G5).

**Target:** Harness integrity (prerequisite for T1–T6). No skill claim.

**Data (provenance):**
- `eu_ets_monthly_prices.json` (repo root) — 134 monthly EUA closes, 2015-04..2026-05. Per `carbonedge/fundamental/data_sources.py` docstring: monthly closing prices (datahub.io-sourced ETS series). Cross-checked against the independent real futures CSV: 134/134 months overlap, median |rel. diff| vs futures monthly mean = 3.6% (consistent with close-vs-mean). REAL.
- `data/raw/carbon_emission_futures_data.csv` — 2,849 daily rows 2015–2026 (real exchange history; used by the daily stages of `run_robust_validation.py`). REAL.
- ⚠️ `scripts/run_savings_backtest.py` additionally reads `data/mock/companies.json` for its per-company € translation block. Those per-company figures are MOCK-derived and are **excluded from all claims here** (iron rule 1). All metrics below use real prices only.

**Model+config:** CarbonEdge decision agent → CVaR optimizer, walk-forward, 48-mo warmup, step=12 → 8 windows, n_paths=4000, seed=42 (`python scripts/run_savings_backtest.py [naive|oracle] 12`). Baselines computed on the same splits by the harness itself (buy-all-at-spot, equal-thirds DCA, random-walk, mean-reversion, always-6mo). DM test on per-window savings.

**Environment:** Windows 11, Python 3.13.7, numpy 2.3.5, scipy 1.16.3. Two missing deps had to be installed: `crosshair-tool` (test-suite import) and **`changepoint_online` (FOCuS regime layer — CRITICAL, see lesson 1)**.

**Reproduction matrix** (pooled % savings agent-vs-baseline; DM p in parens). "Hardening engine" = clean worktree of `origin/hardening-prototype` @5d87b56 (worktree at `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro`; current branch untouched):

| Baseline | Published NAIVE | Repro NAIVE (hardening+FOCuS) | Published ORACLE | Repro ORACLE (hardening+FOCuS) |
|---|---:|---:|---:|---:|
| Buy-all-at-spot | −2.4% (p≈9e-11) | **−2.45% (p=8.9e-11)** | +1.5% (p≈0.48) | **+1.49% (p=0.485)** |
| Uniform DCA | −0.8% (p≈0.72) | **−0.79% (p=0.723)** | +3.8% (p≈0.10) | **+3.76% (p=0.097)** |
| Random-walk | −0.3% (p≈0.94) | **−0.27% (p=0.936)** | +3.6% (p≈0.28) | **+3.58% (p=0.276)** |
| Mean-reversion | −1.4% (p≈0.66) | **−1.36% (p=0.660)** | +2.5% (p≈0.16) | **+2.53% (p=0.158)** |
| Always-6mo | −0.9% (p≈0.79) | **−0.92% (p=0.788)** | +3.6% (p≈0.18) | **+3.63% (p=0.175)** |
| Win rate vs spot | 0/8 | **0/8** | 4/8 | **4/8** |

→ **Exact reproduction to rounding on all 12 published numbers.** Ground truth confirmed: with a no-skill (naive RW-drift) forecast the timing agent *loses* to buy-all-now, significantly; the oracle ceiling is only a few % and mostly insignificant at n=8.

**Engine drift on this branch (documented, not fixed):** `carbonedge/` on `prediction-moonshot` ≠ hardening engine (`git diff origin/hardening-prototype HEAD -- carbonedge/`: `decision_agent.py` 446-line diff, `procurement/optimizer.py` 144-line diff; `backtest.py` `_realized_cost_for_plan` **lacks the hardening fix that charges FREEZE/partial-cover plans for their uncovered tons**). Same-config run on this branch's engine (+FOCuS, post-port): naive spot −1.67% (p=0.073, loses significance), win 1/8; oracle spot +0.40% (p=0.82), DCA +3.19% (p=0.038), win 4/8. Qualitative verdict unchanged, magnitudes differ. **Consequence: G5 economic-gate runs must use the hardening cost-accounting semantics (uncovered-tons charge), otherwise FREEZE windows look artificially cheap.**

**Minimal port applied (harness fix, no logic rewrite):** `run_robust_validation.py` relies on hardening's process-wide PSY runtime switch (`use_asymptotic_psy=True` must make the *per-window* `psy_test()` calls skip the O(n_sim·T²) bootstrap; without it the daily stages stall exactly as the script docstring warns). Ported verbatim from `origin/hardening-prototype`: `set_runtime_asymptotic()/get_runtime_asymptotic()` + the `use_asymptotic or _RUNTIME_ASYMPTOTIC` fallback into `carbonedge/enhancement/psy_bubble.py`, and the set/reset calls into `carbonedge/backtest.py::run_backtest`. Default behaviour (bootstrap+cache) unchanged for all other callers; `pytest carbonedge/tests/` still 20 passed after the port.

**Test suite:** `pytest carbonedge/tests/` → 20 passed (after `pip install crosshair-tool`).

**`run_robust_validation.py` status:** RUNS on this branch after the minimal PSY-switch port below (before it, the daily stages stalled in per-window bootstrap). No published per-stage reference numbers exist in-repo (the hardening branch never committed `robust_validation.json`), so these are recorded as the moonshot-engine baseline for future comparison (this branch's engine, naive = honest RW-drift forecast, 1 Mt, seed 42, N_PATHS=3000, PSY_TAIL=504):
- `--stage oracle` (monthly, step=3, n=29): vs spot +1.53% pooled, vs DCA +4.85%, win rate 0.379 → `data/prepared/robust_oracle.json`.
- `--stage multiseed` (naive monthly, 12 seeds 42–53, n=29 each): spot pooled mean +0.35% (std 0.0000 — naive path is seed-invariant, optimizer MC converged), DCA +3.71% (std 0.0000); seed-42 DM p: spot 0.766, DCA 0.123 → `data/prepared/robust_multiseed.json`.
- `--stage daily_nonoverlap` (real daily futures CSV, warmup=504, step=126, n=19 independent windows, 155 s): vs spot −0.39% pooled (DM p=0.834; stationary-bootstrap 95% CI on per-window mean [−8.90%, +3.45%] — includes 0), vs DCA +4.12% (DM p=0.036; CI [+2.20%, +10.73%] — excludes 0) → `data/prepared/robust_daily_nonoverlap.json`. Consistent with ground truth: no timing skill vs buy-all-now; the apparent DCA edge is a known artifact of comparing against a strategy that ignores the deficit deadline structure, not alpha.
- `--stage daily_overlap` (~105 overlapping windows, est. ~15 min) launched detached; results land in `data/prepared/robust_daily_overlap.json` + merged `data/prepared/robust_validation.json` after `--stage merge` (already merged oracle+multiseed+nonoverlap).

**Gates:** G1 n/a (no skill claim) · G2 verified — harness is walk-forward, 48-mo warmup, features at decision time · G3 this experiment *is* the independent replication of the published numbers · G4 ledger row added (excluded from BH family — reproduction, not a hypothesis test) · G5 n/a.

**Skeptic verdict:** Published numbers reproduce exactly under the pinned engine + full dependency set. Harness trusted. The `changepoint_online` dependency silently changes results when absent — must be pinned.

**Wall-time:** ~50 min.

**Lesson → next action:**
1. **Silent dependency hazard:** without `changepoint_online`, FocusDetector logs a warning and disables itself; naive-vs-spot shifts from −2.45% (p=8.9e-11) to −1.83% (p=2.6e-9). Any fresh environment MUST `pip install changepoint_online crosshair-tool` before running gates.
2. Economic backtests for G5 must run against hardening engine semantics (worktree kept at `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro`) or port the uncovered-tons charge into this branch first.
3. Per-company € translation in `run_savings_backtest.py` touches `data/mock/companies.json` — strip or ignore for moonshot claims.
4. Daily-resolution robust stages are compute-heavy (PSY + per-window optimizer); keep the script's runner-side bounds (PSY_TAIL=504, n_paths=3000) for nightly loops.

---

## Infra D1 — EEX auction panel          [status: DONE]

**What:** `data/moonshot/auction_panel.parquet` — 2,007 EUA primary-market auctions, 2017-01-09..2026-07-03, built by `scripts/build_auction_panel.py` (rerunnable; parquet is local-only since `/data/` is gitignored). No hypothesis tested — **no G4 ledger row** (same convention as Infra F2).

**Data (provenance — all REAL, EEX public auction reports, sheet "Primary Market Auction", header row 6):**
- Local (pre-existing on branch): `data/moonshot/eex_auction_{2023,2024,2025,2026}.xlsx`.
- Downloaded 2026-07-05 from `https://public.eex-group.com/eex/eua-auction-report/emission-spot-primary-market-auction-report-{YEAR}-data.xlsx` (2020–2022) and `...-data.xls` (2017–2019) → `data/moonshot/eex_auction_{2017..2022}.{xls,xlsx}`. All 6 returned HTTP 200 (83–270 KB), no 404s, so no year skipped.

**Filters:** EUA only via `Contract == 'T3PA'` (drops `EAA3` = EUAA aviation, 57 rows total); cancelled auctions dropped via `Status != 'successful'` (1 in 2020, 2 in 2022; Status column exists 2020+ only — pre-2020 files list no cancelled rows).

**Schema:** `date, auction_name, clearing_price, min_bid, max_bid, mean_bid, median_bid, volume, total_bids, n_bidders, cover_ratio (=total_bids/volume), bid_dispersion (=max_bid−min_bid), skew (=mean_bid−median_bid), source_file`. Euro-sign column headers are encoding-mangled in the raw files → columns matched by prefix, not exact name.

**Row counts per year (EUA, post-filter | of which EU common-auction venue `CAP\d[- ]EU`):**

| Year | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 (→Jul 3) |
|---|---|---|---|---|---|---|---|---|---|---|
| All venues | 201 | 203 | 208 | 209 | 223 | 213 | 215 | 213 | 213 | 109 |
| EU venue only | 137 | 139 | 140 | 139 | 132 | 142 | 143 | 142 | 142 | 73 |

The spec's "~120–140/yr CAP3-era" expectation matches the **EU-venue-only** series (132–143/yr); the full panel additionally carries DE (~35/yr), PL (~30/yr) and NIR venues — kept, distinguishable via `auction_name`.

**Validation (all enforced in-script; build fails on violation):**
- 0 NaN in `clearing_price` and all other numeric fields (post-filter); 0 duplicate `(date, auction_name)` rows.
- Computed `cover_ratio` cross-checked against EEX's own rounded "Cover Ratio" column: max |diff| ≤ 0.006 on all 2,007 rows.
- Ordering sanity on every row: `min_bid ≤ clearing_price ≤ max_bid`; clearing range 4.26–97.51 €/t (min Jan/May-2017 ≈ €5 era, max Feb-2023 ≈ record €100 era — consistent with known EUA history).
- Spot-checks vs raw file values: 2023-12-18 CAP3-EU (clear 66.49, vol 3,041,500, bids 4,527,000, 17 bidders) and 2023-12-15 DE (clear 66.60, vol 2,151,000, bids 3,461,000, 17 bidders) — exact match.

**Feature ranges (for E1 sanity):** cover_ratio min/med/max = 1.01/1.85/6.56; n_bidders 12/23/32; median bid_dispersion 16.0 €/t (max-bid column contains fantasy high bids, e.g. 120 vs clear 66 — dispersion is heavy-tailed, treat with care); skew median +0.05, q05/q95 = −0.93/+1.12.

**Caveat for E1:** auction-vs-secondary spread work still needs the carry-strip (`S_t·(1 − r·τ_Dec)`) noted in RESEARCH_INPUTS.md pitfall 3 — this panel deliberately contains auction-side fields only.

**Wall-time:** ~12 min.

---

## Infra D2 — daily price + driver matrix          [status: DONE]

**Deliverable:** `data/moonshot/daily_drivers.parquet` — **2,848 rows × 14 cols, 2015-04-30 → 2026-05-29** (one row per EUA trading day) + coverage report `data/moonshot/daily_drivers_coverage.json`. Builder: `moonshot/build_daily_drivers.py` (`python -m moonshot.build_daily_drivers [--refresh|--offline]`); all raw HTTP responses cached in `data/moonshot/raw/` so the build is reproducible offline. No hypothesis tested — ledger row marked infra, excluded from BH family.

**Data provenance (ALL REAL, fetched 2026-07-05):**
- `eua_settle/open/high/low/volume` — `data/raw/carbon_emission_futures_data.csv` (real exchange daily history, 2,848 rows; `Vol.` "0.82K" strings parsed to numeric). `eua_logret` = Δlog(settle).
- `ttf_gas_close` (Dutch TTF front-month, EUR/MWh), `coal_api2_close` (Rotterdam API2, USD/t), `brent_close` (ICE Brent, USD/bbl), `co2_etc_close` (CO2.L carbon ETC, cross-check) — Yahoo v8 chart API with **explicit `period1=1104537600&period2=1783296000&interval=1d`** + UA header (range=max weekly-degradation pitfall avoided; builder asserts median step ≤ 4d). Raw JSON: `data/moonshot/raw/yahoo_*.json`.
- `brent_fred` (DCOILBRENTEU, USD/bbl), `fx_usdeur` (DEXUSEU, USD per EUR) — FRED no-key `fredgraph.csv`. Raw: `data/moonshot/raw/fred_*.csv`.
- `ecb_dfr` (deposit facility rate, %) — ECB SDMX `FM.D.U2.EUR.4F.KR.DFR.LEV?format=csvdata`. Raw: `data/moonshot/raw/ecb_dfr.csv`.
- `power_de` (Germany daily wholesale power, EUR/MWh) — Ember European wholesale electricity daily CSV (CC-BY-4.0), filtered Country == Germany. Raw: `data/moonshot/raw/ember_daily_prices.csv`.

**Join logic:** spine = union of *trading* dates (EUA + 4 Yahoo + 2 FRED) clipped to the EUA sample range → 2,874 dates; calendar series (ECB DFR, Ember power — 7-day calendars) join without contributing spine dates. Forward-fill **limit 3 trading rows** on all columns EXCEPT `ecb_dfr`, which is a step-function policy rate and is filled without limit (documented exception). Final matrix keeps only EUA trading days (26 non-EUA trading dates dropped, counted in report). No back-fill anywhere → every value known at decision time (features-at-origin safe).

**(a) EUA settlement validation vs `data/raw/eua_prices_monthly.json`:** 65/65 overlapping months compared. Median |rel. diff| vs futures monthly mean **5.8%**, but max **25.7%** — ⚠️ the monthly JSON is **unreliable in 2024**: it claims Jan-2024 = 83.1 / Feb-2024 = 77.5 EUR while real futures averaged 66.6 / 57.6 EUR (EUA actually crashed to ~55–65 EUR in early 2024; the futures CSV matches market history, the JSON does not). Independent confirmation the CSV is genuine: **CO2.L daily log-return correlation = 0.961** over 1,185 overlapping days. → Futures CSV is the price source of truth for all moonshot work; `data/raw/eua_prices_monthly.json` must NOT be used as a reference/label series.

**Gap report (futures CSV):** zero weekend rows; 44 missing business days over 11.1 years (exchange holidays); largest gaps 5 calendar days (Easter/Christmas breaks, 13 occurrences); no unexplained holes.

**Coverage after ffill (final 2,848 rows):** eua_* 100% · brent_close 100% · brent_fred 100% · fx_usdeur 100% · ecb_dfr 100% · power_de 100% · coal_api2_close 96.2% (starts 2015-05-05) · **ttf_gas_close 77.5% (Yahoo TTF=F history only starts 2017-10-23)** · **co2_etc_close 41.6% (ETC inception 2021-10-18; cross-check column, not a feature)**. Sanity ranges all match known history (TTF max 339 EUR/MWh Aug-2022; coal max 438 USD/t Sep-2022; DFR −0.5→4.0%; power_de min −21 EUR/MWh; EUA min 3.93 in 2016).

**Consequences for E2–E5:** models using TTF gas as covariate effectively start 2017-10 (~2,200 usable rows); full-history models get coal/Brent/FX/DFR/power at 100%. `co2_etc_close` is reserved as integrity cross-check only.

**Wall-time:** ~12 min.

---

## Research D4 — sybilion-battery-design          [status: DONE]

Research-only (no jobs submitted, no hypothesis tested — **no G4 ledger row**, same convention as Infra F2/D2). Full spec: `moonshot/sybilion_battery_spec.md`.

- **Account probed live (2026-07-05):** balance **8,723c (EUR 87.23)** via `GET https://api.sybilion.dev/api/v1/me` (the bare `sybilion.dev` host 403s — always use `api.`); tier 2 → **10 concurrent jobs**, 600 rpm. Battery cap set to **5,500c (EUR 55)** → worst-case end balance 3,223c ≥ the 3,000c hard stop.
- **Per-job cost evidence** (`/api/v1/usage`, all 7 historical jobs): full 134-pt monthly EUA with `backtest:true` + 5 keywords = **382–386c, ~13 min**; truncated-series jobs (June-29 live-accuracy test) = **12–50c, 20–96 s**. Cost ≈ 0.5c/credit ≈ 30c/min compute → battery runs `backtest:false` (external scoring via `moonshot/eval.py` makes the server-side backtest artifact redundant) — the dominant cost lever. Intra-batch cost decline (50→45→15→12c) suggests server-side signal-retrieval caching; pilot measures it before committing.
- **Battery:** 21 EUA origins (quarterly 2021-01..2025-10 + 2025-11), h=6, on the REAL `eu_ets_monthly_prices.json` (Exp #0 provenance), production request config held fixed; 126 pointwise monthly scores (G2 ≥40 ✓). Baselines (RW-drift bands / seasonal-naive / GARCH(1,1)-RW) computed on identical truncations BEFORE any submission. Secondary leg: 3 real emissions CSVs (deuna/lengerich/salzgitter) × 4 origins, gated on a zero-cost EUTL provenance cross-check (±15% annual sums) — unverified ⇒ leg dropped.
- **Execution:** 2-job pilot (longest + shortest truncation, sequential to isolate cache & length effects) → budget ladder (≤60c full 33 jobs ≈ EUR 20; …; >450c abort) → batches of 5 concurrent, poll 15 s, `/me` between batches, abort at cap/instability/shape-drift; verdict floor 12 origins.
- **Key epistemic caveat recorded:** truncation cannot exclude lookahead via Sybilion's signal-retrieval index or pretraining on the realized 2021–2026 path ⇒ **PASS = upper bound on live skill; FAIL is conclusive.**

**Wall-time:** ~35 min (research + live API probes).

---

## Infra D3 — REAL EUTL installation-level compliance panel          [status: DONE]

**Deliverable:** `data/moonshot/eutl_compliance.parquet` — **411,516 rows × 17 cols, 19,596 installations, years 2005–2025** (one row per installation × compliance year, EU-ETS only; Swiss-ETS mirror rows and Effort-Sharing rows dropped). **DE 3,130 / AT 300 installations.** Verified emissions 2005–2023, free allocation 2005–2025. Builder: `moonshot/build_eutl_compliance.py` (`python -m moonshot.build_eutl_compliance [--offline]`). Validation report: `data/moonshot/eutl_compliance_validation.json`. **This REPLACES the synthetic Climate-TRACE seasonal panel for the WHAT-volume axis** (annual resolution only — compliance data, not price features). No hypothesis tested — ledger row marked infra, excluded from BH family.

**Data provenance (ALL REAL, fetched 2026-07-05):**
- **EUTL (Union Registry) installation-level dump** — euets.info (J. Abrell, `github.com/jabrell/eutl_scraper`), direct S3 zip `https://euets-info-public.s3.eu-central-1.amazonaws.com/eutl_2024_202410.zip` (59 MB; link mined from the euets.info `/download` page markdown — the page itself is a React SPA, but the S3 links are plain HTTP GET, **no login/JS wall**). EUTL version **15.1.3EUTLP03-10-2024** (Oct 2024 snapshot — newest published; probed for 2025/2026 versions on the same bucket: 403/absent). Zip cached at `data/moonshot/raw/eutl_2024_202410.zip`, NOT committed (size); script re-downloads.
- **Cross-check (independent aggregate):** EEA "EU ETS data viewer" database Apr 2026 (2005–2025), `ETS_Database_April_2026.xlsx` from the EEA SDI Nextcloud share `https://sdi.eea.europa.eu/datashare/s/sptXqwkQr5g7Bp5` (found via datahub record `24567358-d375-4dff-87d7-d9943c68f5e0`; WebDAV with share token as basic-auth user — scriptable). Committed at `data/moonshot/raw/ETS_Database_April_2026.xlsx` (3.1 MB).
- The EEA "CSV" route from the task spec resolves to this **aggregated** country×activity×year database — it is NOT installation-level; the euets.info EUTL dump is the installation-level source. pyeutl install not needed (raw CSVs inside the zip parsed directly).

**Validation (asserted in builder, results in `eutl_compliance_validation.json`):**
- Stationary (non-aircraft, non-maritime) verified-emission sums per country/year vs EEA "2. Verified emissions" (activity 20-99): **worst relative deviation 0.040% over all 22 DE/AT × 2013–2023 cells** (two independent processing chains of the Union Registry agree).
- Spot checks match public record: DE stationary 2023 = 289.5 Mt (EEA: 289.34 Mt); largest AT emitters 2023 = Voestalpine Stahl Linz (8.67 Mt), Voestalpine Donawitz (2.74 Mt), OMV Raffinerie Schwechat (2.58 Mt).
- Installation-metadata join: 0 compliance rows without installation meta; `registry_id` == `installation_id` prefix for 100% of installations.

**Schema:** `installation_id, year, verified_emissions, free_allocation, sector, country` (required) + `allocated_total, allocated_new_entrance, allocated_10c, surrendered, balance, phase, activity_id, nace_id, installation_name, is_aircraft, is_maritime`.

**Caveats for downstream use:** annual resolution; Oct-2024 snapshot ⇒ **no verified emissions for 2024/2025** (2024 compliance round closed after snapshot; EEA aggregate xlsx has 2024–2025 country×sector values incl. gap-filled estimates if needed); free-allocation rows for 2026+ are zeros and were dropped; `verified_emissions` NaN = not reported (closed/exempt installation-years), not zero.

**Wall-time:** ~25 min.

---

=== ITERATION 1 SUMMARY ===          (written 2026-07-05 ~03:30 CEST, branch `prediction-moonshot`)

## What ran / gate status

| Item | Status | Gates | One-line result |
|---|---|---|---|
| Infra F2 — shared eval module (`moonshot/eval.py`) | DONE | n/a (infra) | 48 tests green; walk-forward splits + purge/embargo, pinball/CRPS/MASE/QLIKE/coverage, DM(NW-HAC+HLN), BH helper, leakage guards |
| Exp #0 — harness repro | **PASS** | G2 ✓ G3 ✓ (repro IS the replication); G1/G5 n/a | All 12 published floor/ceiling numbers reproduce exactly (naive spot −2.45%, p=8.9e-11, win 0/8; oracle 4/8). Harness trusted. `changepoint_online` is a silent-dependency hazard — must be installed. |
| Infra D1 — EEX auction panel | DONE | n/a | 2,007 real EUA auctions 2017-01..2026-07, validated vs EEX's own cover-ratio column and spot-checks |
| Infra D2 — daily driver matrix | DONE | n/a | 2,848 EUA trading days × 14 cols, all-real (futures CSV + Yahoo/FRED/ECB/Ember), ffill≤3, features-at-origin safe. Flagged `data/raw/eua_prices_monthly.json` as UNRELIABLE in 2024 (up to 25.7% off) — banned as reference series. |
| Research D4 — Sybilion battery spec | DONE | n/a | 21-origin truncation battery designed, budget ladder + abort rules; PASS = upper bound only (possible index lookahead), FAIL = conclusive |
| Infra D3 — EUTL compliance panel | DONE | n/a | 411,516 installation-year rows (19,596 installations, 2005–2025) from euets.info Union-Registry dump; worst dev vs independent EEA aggregate 0.040%. Synthetic Climate-TRACE panel fully replaced. **D3 is NOT blocked — no retry needed.** |
| E-SYB baselines + Pilot A | PARTIAL | G2 pending (needs ≥12 origins) | Naive band baselines committed pre-submission (d5c040a). Pilot A (origin 2025-10) submitted 01:01 UTC; runner process died post-submit; job settled server-side at **411c**; artifact recovered + scored during this summary: Sybilion CRPS 4.632 vs best naive (seasonal-m12) 4.523 → **ratio 1.024 (does NOT beat best naive on this 1 origin)**; beats RW-drift-log (6.79) and GARCH11-log (6.65); ~ties RW-arith (4.68). n=1 → no inference. |
| E1 — auction discount OOS (exp002) | RAN, entry pending | G2 ✓ (837 OOS folds ≥ 40) G4 row added (provisional) | `moonshot/experiments/exp002_auction_discount.py` on 987 auctions 2021-10..2026-05: roll20 MAE 1.3244 beats zero 1.4384 (p=5.73e-5); expanding (p=0.986) and ridge (p=0.746) FAIL vs zero — only the rolling-mean-of-discount carries signal, feature models add nothing. Full EXPERIMENTS.md entry + skeptic verdict still owed by the E1 task. |

**Passed:** Exp #0 (repro). **Failed:** E1's ridge/expanding legs (vs zero baseline). **No experiment has yet cleared the full G1–G5 chain** — iteration 1 was deliberately infra + floor-setting.

## Spend status (live probe 2026-07-05 ~01:25 UTC)

- `GET https://api.sybilion.dev/api/v1/me` → **balance 8,311c (EUR 83.11)**, tier 2, tranche expires 2026-09-13.
- Spent tonight: **412c** (Pilot-A job 411c + rounding). Headroom above the 3,000c hard stop: **5,311c**.
- **Cost-model finding (kills a D4 assumption):** `backtest:false` did NOT make the job cheap — Pilot A (train 127 pts) cost 411c, same league as the historical 382–386c `backtest:true` jobs. The cheap 12–50c June-29 jobs were SHORT truncations ⇒ cost likely scales with series length / signal retrieval, not the backtest flag. **Do not launch batch 2 before Pilot B (origin 2021-01, shortest series) resolves the cost curve.** At a pessimistic 411c/job the remaining budget affords ~12 more jobs — exactly the spec's 12-origin verdict floor, with zero slack.

## Data inventory — data/moonshot/*.parquet (all REAL, local-only; /data gitignored, builders committed)

| File | Shape | Provenance |
|---|---|---|
| `auction_panel.parquet` | 2,007 × 14 | EEX public auction reports 2017–2026 (Infra D1) |
| `daily_drivers.parquet` | 2,848 × 14 | Futures CSV + Yahoo/FRED/ECB SDMX/Ember, fetched 2026-07-05, raw cached (Infra D2) |
| `eutl_compliance.parquet` | 411,516 × 17 | euets.info EUTL dump Oct-2024 + EEA Apr-2026 cross-check (Infra D3) |
| `auction_discount_dataset.parquet` | 1,985 × 53 | D1 panel ⨝ daily futures settle (E1/exp002 feature set) |
| `sybilion_battery/origin_2025-10.json` | 1 artifact (6 months × 19 quantiles, 0 validation issues) | Sybilion job 60b5fc45, recovered post-crash |

## PRIORITIZED QUEUE — ITERATION 2

1. **E2 GARCH/HAR-RV volatility (h ∈ {1,5,21}d)** — top priority, prior HIGH (best-replicated skill in EUA literature). `daily_drivers.parquet` ready; `pip install arch`. Baselines FIRST on identical splits: EWMA(λ=0.94) + GARCH(1,1) on QLIKE via `moonshot/eval.py`. DM one-sided, row into G4 ledger.
2. **Sybilion battery Pilot B (single job, origin 2021-01, shortest series)** — resolves whether cost scales with series length (expected ≪411c) or is flat (~411c ⇒ battery barely affordable). One job, decision-relevant, then STOP and re-plan the ladder. Hard stop stands at 3,000c.
3. **E3 calibrated bands + Chronos-2 zero-shot** — run the **E4 classical floor first** (statsforecast AutoARIMA/AutoETS/AutoTheta — MANDATORY per RESEARCH_INPUTS before crediting any foundation model), then Chronos-2 zero-shot + conformal band calibration on the same folds. Coverage + CRPS vs floor.
4. **Sybilion battery batch 2** — ONLY after Pilot B fixes the cost curve. Budget ladder re-derived; verdict floor 12 origins; abort rules from D4 spec unchanged; log every settle to `moonshot/sybilion_battery_spend_log.jsonl`.
5. **E6 regime overlay (PSY/GSADF + FOCuS WHEN-gate)** — Brier vs unconditional base rate; economic leg G5 must use hardening cost semantics (uncovered-tons charge; worktree at `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro`).
6. **E5 Chronos fine-tune A/B** — CONDITIONAL: only if E3 shows a pulse (zero-shot within striking distance of the classical floor). LoRA only, vs its own zero-shot.
7. **Hygiene:** E1 task owes its full EXPERIMENTS.md entry + skeptic verdict for the provisional E1a ledger row; `daily_overlap` robust-validation stage results should be checked/merged; end-of-night BH q=0.10 across the whole G4 family.

*(Queue item "D3 retry if blocked" dropped — D3 completed successfully, nothing blocked.)*

---

## Exp #2 — auction-discount (E1, WHERE axis)          [status: PASS — champion roll20; ALL feature models FAIL]

*(Completes the provisional E1a ledger row from iteration 1; run artifacts 03:20–03:32, completion legs 03:40–03:55, this entry written by the iteration-2 E1 task.)*

**Hypothesis:** The carry-adjusted EUA auction discount `d_t = 100·(P_auction − S*_t)/S*_t`, `S*_t = S_t·(1 − r_t·τ_Dec)` (RESEARCH_INPUTS pitfall 3 carry-strip) is forecastable one-auction-ahead, and the forecast is monetizable as a venue rule (auction vs secondary).

**Target:** T-auction (E1 in RESEARCH_INPUTS §1). Horizon = next auction, h=1.

**Data (provenance — all REAL):**
- `data/moonshot/auction_discount_dataset.parquet` (1,985 × 53) = EEX auction panel (Infra D1, 2,007 auctions) ⨝ `daily_drivers.parquet` (Infra D2) via `moonshot/experiments/exp002_auction_discount.py::build_dataset` (22 auctions dropped for missing same-day settle). Label uses SAME-DAY front-Dec futures settle; carry rate = ECB DFR known strictly before the auction day (merge_asof backward, `allow_exact_matches=False`); τ = auction date → last Monday of December (ICE convention, documented simplification).
- **Data-integrity finding (recorded during iteration 1):** the futures CSV is only independently validated from **2021-10-18** (CO2.L return-corr 0.961). Pre-2021 it runs 5–10% above the EEX clearing series, contradicts known market history (claims 27.42 EUR on 2018-09-10; the 2018 high was 25.79 intraday) and implies impossible same-day arbitrages at cover-ratio~2 auctions. Pre-2021 labels are therefore UNVERIFIABLE (iron rule 1) → **HEADLINE = validated era 2021-10-18+ (987 auctions); full-panel run is a flagged sensitivity only.**

**Decision-time discipline:** features = strictly-prior auction outcomes (lags/rolls of d, cover ratio, dispersion, skew, per-venue lags), strictly-prior-day driver moves (EUA 1d/5d returns, vol20, gas/coal 5d — merge_asof backward, no exact match), and ex-ante-known metadata (announced volume, venue, weekday, carry term). Same-day settle appears ONLY in the label. Programmatic `LeakageError` asserts at build time; walk-forward via `moonshot/eval.py::walk_forward_splits` (expanding, min_train=150, step=1, h=1) → **837 OOS folds 2022-07-04..2026-05-29**.

**Models & baselines (baselines computed on identical splits BEFORE the models):** zero (d=0), expanding mean, rolling-20 mean (champion), ridge (α=1, 31 features, median-impute+standardize fit on train fold only), LightGBM (300×15 leaves, refit every 5 folds — stale model uses strictly older data), linear QuantReg (τ∈{.1,.25,.5,.75,.9}, refit every 10) vs unconditional empirical-quantile baselines, event leg P(d<−0.1%) vs expanding base rate.

**Metrics (validated era, 837 OOS folds; MAE in %-points of d; DM = one-sided NW-HAC+HLN):**

| Leg | MAE | p (vs zero) | p (vs roll20) | Verdict |
|---|---:|---:|---:|---|
| zero | 1.4384 | — | 1.000 | baseline |
| expanding | 1.4815 | 0.986 | 1.000 | FAIL (worse than zero) |
| **roll20 (champion)** | **1.3244** | **5.73e-5** | — | **PASS (−7.9% vs zero)** |
| ridge | 1.5005 | 0.746 | 0.973 | FAIL |
| LightGBM | 1.4447 | 0.570 | 0.99997 | FAIL |
| QuantReg median | 1.6186 | — | — | FAIL |

Quantile/probability legs: QuantReg avg pinball 0.5779 vs expanding-q 0.5369 (p=0.935) vs roll20-q 0.4763 (p=0.99995) → FAIL. Event leg: **Brier 0.2442 vs expanding base rate 0.2633 (−7.2%), p=6.66e-3 → PASS** (the only feature-conditional signal that survives; threshold −0.1% pre-registered as the econ participation threshold).

**G1 shuffled-target (every 10th fold, n=84):** ridge 1.4255, LGBM 1.6248 vs zero 1.2828 / roll20 1.3091 on the same folds — shuffled "skill" ≤ baselines, i.e. vanished. No leak signature.

**Sensitivities:** ridge α∈{0.3,3} → skill vs roll20 −13.8%/−12.4% (still negative); LGBM leaves∈{7,31} → −5.6%/−6.8%; roll-window sweep w∈{10,15,20,25,30} → skill vs zero +7.5/+8.8/+7.9/+7.9/+7.0%, all p≤3.7e-4 (`exp002_econ_priorday.json::roll_window_sensitivity_vs_zero`) — the champion is not a window-choice artifact.

**Full-panel sensitivity (FLAGGED — NOT evidence, excluded from BH family):** 1,985 auctions 2017-01..2026-05, 1,835 OOS folds (`exp002_results_fullpanel.json`, wall 868 s). Mean d = **−2.78%** (sd 4.10, 74% of auctions "below" secondary) — dominated by the pre-2021 label bias. Everything "passes" spectacularly (roll20 MAE 1.551 vs zero 3.277, p=3.6e-111; ridge p=7.4e-76; LGBM p=1.3e-98; quantreg Brier 0.144 vs 0.212, p<1e-3) and always-auction "earns" +0.524 EUR/t at win-rate 0.71 — the impossible risk-free same-day arbitrage that triggered the era ban in the first place. These numbers quantify the contamination; they support no claim.

**G5-lite economics (task-spec leg, `moonshot/experiments/exp002_econ_priorday.py`; replication guard vs landed JSON passed at 1e-9):** strategy "bid at auction iff roll20 forecast < −0.1%, else secondary" vs "always secondary at prior-day settle", 0.05 EUR/t auction fee, 1 t per OOS auction. OOS-era mean d = **+0.111%** (auctions cleared ABOVE carry-adjusted secondary on average OOS — sign flip vs the −0.089% full-era mean; this is why expanding fails and adaptivity wins).

| Strategy (vs always-secondary @ prior-day **carry-adjusted** settle) | part-rate | mean EUR/t (all 837) | EUR/t per participation | win rate | p (vs always-sec) | p (vs always-auction) |
|---|---:|---:|---:|---:|---:|---:|
| always-auction | 1.00 | −0.163 | −0.163 | 0.47 | 1.000 | — |
| rule: expanding < −0.1% | 0.98 | −0.147 | −0.149 | 0.48 | 0.9997 | 4.6e-4 |
| **rule: roll20 < −0.1%** | **0.54** | **+0.105** | **+0.196** | **0.59** | **4.55e-5** | **9.0e-17** |

- Raw (non-carry-adjusted) prior-day sensitivity: always-auction shows a spurious **+0.840 EUR/t** "gain" (p=5e-70) — that is cost-of-carry, not alpha (pitfall 3 confirmed empirically; any demo number MUST use the carry-adjusted comparison, where always-auction is **negative**).
- Same-day-S* benchmark convention (iteration-1 landed leg): rule_roll20 +0.157 EUR/t, p=8.2e-7 vs always-secondary, p=1.1e-15 vs always-auction — consistent across both benchmark conventions.

**Gates:**
- **G1 ✓** leakage asserts green; shuffled-target skill vanishes; no NaN/degenerate forecasts.
- **G2 ✓** champion −7.9% MAE vs zero on 837 OOS folds (≥100; ≥2% min effect).
- **G3 (raw) ✓ pending BH** — p=5.73e-5 one-sided DM-HLN; enters the end-of-night BH q=0.10 family together with every other leg (raw p's in ledger rows E1a–E1g). No SPA run (single champion vs single benchmark; BH covers the family).
- **G4 ✓ (with a flag)** — skill positive in both temporal halves (H1 +1.7%, H2 +15.1%), 8-chunk rolling win-rate 5/8 = 62.5% ≥ 55%, window sweep stable. FLAG: the edge is heavily H2-concentrated (2024+ auction-premium era); H1 is barely positive.
- **G5-lite ✓ marginal** — +0.105 EUR/t mean over ALL OOS auctions (+0.196 per participation) clears 2× the 0.05 fee (0.10) but NOT the stricter 2×0.20 round-trip haircut; win-rate 59% ≥ 55%. Full G5 (CVaR-optimizer windows, `src/backtest_e2e.py`, hardening cost semantics) NOT attempted — the venue rule does not change WHAT/WHEN volume, so the CVaR-window translation is a different experiment.

**Skeptic verdict:** The champion is embarrassingly simple — a rolling mean of the last 20 discounts; every feature model (ridge/LGBM/QuantReg) is WORSE than this and worse than predicting zero. What roll20 really does is track the slow-moving auction-premium regime (d flipped from negative to persistently positive in the OOS era), and the economics of the rule come from *staying out of auctions during premium regimes* as much as from picking discounts (per-participation win rate only 59%). The pre-2021 label ban is load-bearing: the full-panel numbers are label-contaminated and flagged accordingly. The Brier PASS (E1f) is an isolated significant among 7 legs — real, but let BH adjudicate. Economic caveats: secondary execution at settle assumes zero bid-ask/slippage; 0.05 EUR/t fee is an assumption; equal 1 t per auction is not a procurement schedule; EEX auction access requires membership. Claim shipped: **venue-tilt overlay** (auction vs secondary), NOT price alpha.

**Wall-time:** iteration-1 runs ~6 min compute; iteration-2 completion (prior-day econ leg + window sweep + full-panel sensitivity + entry) ~35 min.

**Lesson → next action:**
1. Ship roll20 participation rule (threshold −0.1%) into the decision agent as the WHERE/venue signal — it is data-cheap (needs only past auction results + prior-day settle + DFR).
2. Stop feature-engineering this target: 3 model families failed G2 vs the rolling mean (kill criterion "3 variants failing ⇒ abandon" applies to the *feature-model* family; the champion stands).
3. The event-probability leg (E1f) could later gate participation probabilistically, but the deterministic rule already captures the economics — do not spend more iterations here.
4. End-of-night: run `benjamini_hochberg` over ledger rows (E1a, E1b, E1c, E1d, E1e, E1f, E1g + all other families' raw p's) at q=0.10.

---

## Skeptic V-E1 — adversarial replication of Exp #2          [status: DONE — E1a CONFIRMED, E1g CORRECTED]

*(Iteration-2 H2 task, 2026-07-05. Fresh code path: `moonshot/experiments/exp002_skeptic.py` → `exp002_skeptic.json` + `exp002_skeptic_stdout.log`. Label, carry strip, expiry calendar, joins and walk-forward all re-implemented independently of `exp002_auction_discount.build_dataset`; DM re-verified both via `moonshot/eval.py` and a hand-rolled NW-HAC+HLN.)*

**(a) TARGET vs DECISION settlement timing — CONFIRMED, no leakage.**
- Independent label reconstruction from the raw parquets (own venue map, own last-Monday-of-December expiry, own DFR-asof, own carry strip): `d_pct` and `s_star` match the landed dataset with **max |diff| = 0.0** on all 1,985 rows.
- Driver features are strictly prior: the `eua_ret_1d` attached to every auction row equals the log-return ending on the **prior trading day** exactly (max |diff| = 0.0, independent searchsorted join). DFR date < auction date asserted on every row. Same-day settle appears in the LABEL only.
- **0 duplicate auction dates** (validated era and full panel) ⇒ the roll20 signal (labels `≤ origin`) uses only auctions on strictly earlier dates; a label resolves at EOD (clearing ~11:15 + settle ~EOD) and the next bid is ≥ next day 11:00 — no ordering violation.
- Remaining definitional nuance (not leakage): the label compares an ~11:00 clearing to the same-day **EOD** settle, so `d` embeds intraday drift as proxy noise. The prior-day econ convention (E1g) avoids same-day info entirely and stays positive at baseline assumptions — conventions agree.

**(b) Join alignment — CONFIRMED, benign; one clarification.** The "22 auctions dropped for missing same-day settle" are NOT scattered holiday holes: they are the **contiguous 2026-06-01..2026-07-03 tail** — the futures CSV simply ends 2026-05-29. Within the overlapping range every auction date has a settle. 0 weekend auctions; prior-day gaps are exactly {1 d ×1550, 3 d ×426 (Mondays), 5 d ×9 (holiday bridges)} and the carry adjustment uses the actual gap. No weekend/holiday misalignment anywhere.

**(c) Regime stability 2023–2026 — CONFIRMED in aggregate, CORRECTED in structure.** Headline replicates exactly (zero 1.4384 / roll20 1.3244, module p = hand p = **5.73e-5**). Scored only on 2023+ (n=728): skill **+7.9%, p=2.66e-4** → survives. Also outlier-robust: dropping the 5/10/20 largest |loss-diff| folds keeps p ≤ 6.9e-4; per-venue uniform (EU +7.8%, DE +8.8%, PL +7.4%); fold-level win rate 55.6%. **BUT the per-calendar-year decomposition shows the edge is EPISODIC, not steady:**

| Year (OOS) | n | skill vs zero | p (one-sided) |
|---|---:|---:|---:|
| 2022 (Jul–Dec) | 109 | +8.1% | 0.041 |
| 2023 | 215 | **−0.6%** | 0.56 |
| 2024 | 213 | **−0.6%** | 0.59 |
| 2025 | 213 | +23.4% | 4.4e-6 |
| 2026 (Jan–May) | 87 | +13.1% | 0.039 |

Two consecutive flat years (2023–24) — the Exp-#2 "H2-concentrated" flag understated this. G4's stated criteria (both halves positive, 5/8 chunk win-rate, window sweep) still hold, so the gate stands, but the correct model of the signal is: roll20 earns nothing when the discount process sits near zero (2023–24) and earns a lot when a persistent premium/discount regime is in force (2022 volatility era, 2025–26 auction-premium era). Expect long flat stretches in deployment.

**(d) Economics under conservative assumptions — CORRECTED (this is the substantive downgrade).** Signal held fixed at the pre-registered rule (roll20 < −0.1%, part-rate 54%); fee × execution-convention × carry-spread grid (spread stresses DFR as the carry rate — DFR is a money-market **floor**; 3M Euribor/repo ran ~10–60 bp above it in 2022–26, so +50 bp is a plausible-error stress, not a tail scenario). Mean EUR/t vs always-secondary over all 837 OOS auctions (p one-sided vs always-secondary):

| Scenario | same-day S* | prior-day S* |
|---|---|---|
| fee 0.05, spread 0 (landed headline) | +0.157 (p=8.2e-7) | +0.105 (p=4.6e-5) |
| fee 0.10, spread 0 | +0.130 (p=3.2e-5) | +0.078 (p=1.7e-3) |
| fee 0.20, spread 0 | +0.076 (p=9.0e-3) | **+0.025 (p=0.18)** |
| fee 0.05, spread +50 bp | +0.080 (p=6.8e-3) | **+0.028 (p=0.15)** |
| fee 0.10, spread +50 bp | +0.053 (p=0.050) | **+0.001 (p=0.49)** |
| fee 0.05, spread +100 bp | **+0.003 (p=0.47)** | **−0.050 (p=0.97)** |

- The landed E1g numbers replicate exactly (prior-day +0.1052, same-day +0.1568). But the **claim "beats always-secondary" is fragile**: it needs fee ≤ 0.10 AND the DFR carry model to be right to within ~50 bp. Under the arguably-more-accurate Euribor-level carry, the prior-day edge is statistically zero.
- **What IS robust: the rule beats ALWAYS-AUCTION in every one of the 18 scenarios (p ≤ 1e-15)**, because always-auction itself degrades under conservative assumptions (−0.13 to −0.28 EUR/t). The shippable claim is venue-AVOIDANCE — "the roll20 rule tells a compliance buyer which auctions to skip" — not a positive-alpha harvest vs secondary execution.
- These grid p-values are sensitivity analyses of the already-registered E1g hypothesis, NOT new BH-family rows (nothing new is claimed as a discovery; the grid only downgrades an existing claim).

**Verdicts per claim:**

| Claim | Verdict |
|---|---|
| E1a headline (roll20 −7.9% MAE vs zero, p=5.73e-5, 837 folds) | **CONFIRMED** (exact independent replication, module + hand-rolled DM) |
| No same-day information in decision features (leakage) | **CONFIRMED** (all probes 0-diff / 0-violation) |
| Join alignment (weekends/holidays) | **CONFIRMED** — benign; "22 dropped" = post-2026-05 series-end tail, not holes |
| Edge survives 2023–2026 | **CONFIRMED** (+7.9%, p=2.7e-4) with structural correction: episodic — 2023 and 2024 individually ≈ 0% |
| E1g economics (+0.105 EUR/t vs always-secondary) | **CORRECTED** — replicates, but not robust to fee 0.20 or +50 bp carry spread; robust component is the edge vs always-auction (p ≤ 1e-15 everywhere) |

**Consequence for shipping:** frame the roll20 signal as an auction-avoidance overlay with regime-dependent payoff; do not book +0.105 EUR/t as expected savings vs secondary execution. If E1g is ever promoted to a headline demo number, quote the conservative cell (+0.03 EUR/t, n.s.) alongside it or fetch a real 3M Euribor series and re-run the carry strip (cheap follow-up, closes the 50 bp ambiguity).

**Wall-time:** ~25 min.
