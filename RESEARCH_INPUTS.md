# RESEARCH_INPUTS — Overnight Execution Brief (CarbonEdge own-forecast mission, 2026-06-30)

Mission: replace Sybilion with our own prediction stack answering WHAT volume / WHEN / WHERE (EEX auction vs secondary/OTC). Validated hard context: monthly EUA price level ≈ random walk (134 pts, walk-forward, DM); 91% of Climate-TRACE emissions panel is synthetic. Spend the night on targets with demonstrated or plausible skill: **auction-vs-spot spread, volatility, calibrated bands, regimes** — not point-direction ML.

---

## 1. Prioritized Experiment Shortlist

Run in this order. Every experiment pre-registered to `experiments.jsonl` (repo root, create it) before running. Evaluation: pinball/CRPS + coverage, QLIKE, Brier, MAE — **never RMSE alone**. Harness anchors: `carbonedge/backtest_daily.py` (DM + NW-HAC exist; add HLN correction), `src/backtest_e2e.py` (G5 economic windows), `scripts/run_robust_validation.py`, CVaR optimizer `carbonedge/procurement/optimizer.py`.

| # | Experiment | Model(s) | Target | Data | Baselines to beat | Gate goal / prior |
|---|-----------|----------|--------|------|-------------------|-------------------|
| **E1** | **Auction discount model (WHERE)** | rolling-20 mean (champion), ridge, LightGBM, quantile reg → P(d < −τ) | `d_t = (P_auction − S_t*)/S_t*`, S* carry-adjusted via 3M rate: `S_t·(1 − r·τ_Dec)` | EEX auction panel 2017–2026 + futures CSV + ECB rate | d=0 (MAE 1.056), expanding mean (0.865), **rolling-20 (0.667)** | **G5. Prior HIGH** — walk-forward on 628 OOS auctions already shows rolling-20 beats zero by 37%; auction cleared below futures open 79.5% of the time, ≈ €0.86/t |
| **E2** | **Daily volatility (feeds CVaR sizing)** | HAR-RV; EGARCH/GJR via `pip install arch`; stretch: GARCH-MIDAS-EPU | h ∈ {1,5,21}d realized vol | Daily log-returns from futures CSV (2,849 rows) + CO2.L cross-check | EWMA(λ=0.94), GARCH(1,1) on QLIKE | **G5. Prior HIGH** — best-replicated skill in EUA literature (5–20% loss reduction) |
| **E3** | **Calibrated probabilistic bands (the Sybilion replacement)** | (a) RW level + GARCH bands + conformal wrap; (b) Chronos-2 zero-shot `predict_df` with future covariates (`pip install "chronos-forecasting>=2.0"`, `amazon/chronos-2`); (c) TiRex zero-shot (`pip install tirex-ts`, `NX-AI/TiRex`) | Daily close p05–p95, h=1–20 | Futures CSV + driver matrix (gas/coal/Brent/FX/power) + auction-day dummies | Naive-band baseline on CRPS; 80% coverage must land in [72%, 88%] | **G4+. Prior MED-HIGH** — calibration achievable without point skill; covariates are the proven lever |
| **E4** | **Classical floor + neural challenger** | statsforecast AutoARIMA-X, AutoETS, AutoTheta; NBEATSx/NHITS with MQLoss (`pip install statsforecast neuralforecast`) | Daily returns + monthly level (confirmatory only) | Futures + driver matrix; monthly history | naive-1; any foundation-model result not beating these is noise | **G2 floor. MANDATORY** before crediting E3 models |
| **E5** | **Fine-tune A/B** | Chronos-Bolt-small `fine_tune=True` via AutoGluon (LoRA default, cap `time_limit`) vs zero-shot | Daily close h=1–20 | Futures CSV; + covariate-regressor variant | Its own zero-shot | **G2/G3. Prior LOW-MED** — LoRA on ~2.8k pts adds 1–5%, occasionally negative; covariates > FT. LoRA only, never full-FT |
| **E6** | **Regime/bubble monitor (WHEN gate)** | PSY/GSADF explosivity + existing FOCuS/CUSUM (`carbonedge/regime_detector.py`) | Explosive-regime flag → delay buys in bubbles, front-load post-crash | Daily futures CSV | Brier vs unconditional base rate; G5 via timing shift in backtest | **G5 overlay. Prior MED** — dating replicated (2018, 2021); overlay not alpha |
| **E7** | **Stretch (only if E1–E3 done)** | Monthly BVAR + 1–2 fundamental factors (Bastianin-style) | Monthly level/direction | Monthly history + Eurostat IP + drivers | naive RW, honest walk-forward + DM only | Prior LOW — single unreplicated study; monthly n=134 is confirmatory-power only |

Midpoint rule: if nothing passed G3 by mid-loop, pivot order is **vol (QLIKE) → band calibration (CRPS) → auction spread → regime → price level**. Fallback deliverable if all fail: naive point forecast + empirically calibrated quantile bands into the CVaR optimizer.

---

## 2. Data Acquisition List (ranked; all URLs verified 2026-07-05)

**Already local:** EEX auction files 2023–2026 (750 auctions, parse OK) in repo: `data/moonshot/eex_auction_2023..2026.xlsx`. Repo: `data/raw/carbon_emission_futures_data.csv`, `data/raw/eua_prices_monthly.json`.

**P0 — fetch first:**
1. **EEX auction results 2017–2022** (extends panel to ~1,900 auctions): `https://public.eex-group.com/eex/eua-auction-report/emission-spot-primary-market-auction-report-{YEAR}-data.xlsx` (2020+; `.xls` for 2017–2019). Sheet "Primary Market Auction", **header row 6**. Fields: clearing price, min/max/mean/median bid, volume, total bids, #bidders. Cover ratio = total bids / volume. Pre-2017: 404, don't chase.
2. **Yahoo daily drivers** — `https://query1.finance.yahoo.com/v8/finance/chart/{TICKER}?period1=1104537600&period2=1783296000&interval=1d` for **TTF=F** (gas, 2,190 obs), **MTF=F** (coal, 4,724), **BZ=F** (Brent), **CO2.L** (EUA ETC cross-check, 1,188). Explicit `period1/period2` mandatory.
3. **Ember daily DE power**: `https://files.ember-energy.org/public-downloads/price/outputs/european_wholesale_electricity_price_data_daily.csv` (CC-BY-4.0). Alt 15-min: `https://api.energy-charts.info/price?bzn=DE-LU&start=YYYY-MM-DD&end=YYYY-MM-DD`.
4. **FRED CSVs (no key)**: Brent `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU`; EURUSD `...?id=DEXUSEU`.
5. **ECB**: EURUSD `https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=csvdata`; deposit facility rate `https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?format=csvdata` — use DFR as carry-rate proxy for E1 if 3M Euribor isn't trivially fetchable.

**P1 — if time:**
6. Eurostat EU industrial production (monthly demand regressor): `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sts_inpr_m?format=JSON&geo=EU27_2020&nace_r2=B-D&s_adj=SCA&unit=I21`
7. Real EUTL compliance (replaces synthetic Climate-TRACE for WHAT-volume side): EEA CSV `https://www.eea.europa.eu/data-and-maps/data/european-union-emissions-trading-scheme-17/eu-ets-data-download-latest-version`; installation-level via `pip install git+https://github.com/jabrell/pyeutl.git` (zip needs manual browser grab from https://www.euets.info/download). Annual only — not price features.

**P2 — do NOT burn time:** ICE COT/options-implied vol (no free feed; substitute realized vol + cover-ratio/bid-dispersion as positioning proxy), ICAP explorer (JS-gated), Databento (paid), pre-2017 EEX.

**Load order:** (1) remaining EEX files → auction panel with cover ratio + bid dispersion (max−min, mean−median); (2) one Yahoo fetcher + FRED + ECB + Ember → merged daily driver matrix ~2,700 aligned trading days; (3) join auction panel to futures settlement → carry-adjusted discount series; (4) optional EEA/pyeutl.

---

## 3. Gates G1–G5 + Kill Criteria (verbatim from methodology scout)

**Split protocol:** Daily (~2,800 pts): hold out final 12 months (~250 days), touched exactly once per surviving candidate. Walk-forward: expanding window, min train 1,000 days, re-forecast every 5 days, h ∈ {1,5,21}d → ~300 origins. Monthly (134 pts): min train 60, step 1, h ∈ {1,3,6}, confirmatory only. Purged/embargoed CV for tuning inside train window only; embargo = h obs; never tune on walk-forward eval points.

- **G1 — Integrity.** Leakage checklist passes; shuffled-target skill ≈ 0; origin-integrity assert green; no NaN/degenerate forecasts.
- **G2 — Skill vs naive.** On dev walk-forward with ≥ 100 daily (≥ 40 monthly) eval points: MASE < 0.98, or CRPS ratio vs naive-band baseline < 0.98, or QLIKE/Brier ratio < 0.98. Minimum effect size 2% — smaller improvements are noise-mining.
- **G3 — Corrected significance.** One-sided DM (HAC + HLN) p < 0.05 **and** survives family SPA (stationary bootstrap, block ≈ 10 days) / cross-family Benjamini-Hochberg (q = 0.10). Significant-only-before-correction = fail.
- **G4 — Stability.** Skill positive in both temporal halves (pre/post-2021 regime split); win-rate ≥ 55% of rolling sub-windows; ±1 hyperparameter step doesn't flip sign; quantile coverage within band.
- **G5 — Economic gate.** In the procurement backtest (`src/backtest_e2e.py` windows, CVaR optimizer downstream) vs buy-now-100%: (a) mean cost saving > 2× assumed transaction costs (≈ 0.10–0.20 EUR/t round-trip haircut), (b) CVaR95(cost) ≤ buy-now CVaR95 × 1.01, (c) window win-rate ≥ 55%. Then one-shot confirmation on the untouched 12-month holdout — no iteration after seeing it.

Translation rule: statistical skill that doesn't change the buy plan (volume/timing/venue) or improve cost-at-risk is reported but **not shipped** into the agent.

**Kill criteria.** Per experiment: kill immediately if G1 fails (fix code, not model); dev MASE ≥ 1.02 after first full walk-forward and ≤ 2 tuning iterations; improvement < 2%; dies under BH/SPA; sign flips across halves. Per family: 3 variants failing G2 ⇒ abandon target. Loop-level: ≤ 5 experiments/family, ≈ 40 registered tests total; holdout consulted max once per candidate; if nothing passed G3 by midpoint, pivot fully to: (1) volatility, (2) band calibration, (3) auction spread, (4) regime/exceedance, (5) price level.

---

## 4. Honest Predictability Verdicts

| Target | Verdict | Evidence anchor | Tonight? |
|--------|---------|-----------------|----------|
| Price level / direction / returns | **NO** (point); MAYBE monthly w/ fundamentals, unreplicated | Bisiotis 2026 review: ≈ RW across model classes; our own DM result; Bastianin arXiv:2402.04828 lone counter | E7 stretch only |
| Volatility | **YES** — best-replicated skill | HAR-RV > GARCH; GARCH-MIDAS-EPU/-X survive Model Confidence Set; 5–20% loss reduction, 1d–1m horizons | E2, top priority |
| Regime/bubble detection (PSY/GSADF) | **YES** for dating; overlay, not alpha | Replicated episode dating 2018/2021; explosivity since Mar 2018 | E6 buy-timing gate |
| Auction under/over-pricing | **MAYBE-YES, monetizable** | DEHSt: −0.06% to +1.18% deviations; our own OOS test: rolling-20 beats zero by 37% on 628 auctions | E1, top priority |
| EUA vs fundamentals spread / C-spread | **MAYBE** — explains (65–90% at business-cycle freq), weakly forecasts; C-spread mean-reverting | Azzone et al. arXiv:2405.12982; monthly+ horizons only | Features for E3/E7, not standalone |
| Policy/announcement events | **YES** impact, **NO** ex-ante sign | Känzig NBER w31221 | Event calendar → widen bands, pause buys; live risk: Apr-2026 MSR amendment |
| Seasonality / compliance calendar | **NO** (robustly) | Surrender deadline moved 30 Apr → 30 Sep starting 2024 — historical April patterns invalid | Calendar dummies only |
| Band calibration | **Achievable without point skill** | Conformal/quantile methods | E3 — the honest Sybilion replacement |

---

## 5. Top 5 Pitfalls

1. **Look-ahead leakage** — the #1 failure mode in the EUA-ML literature (full-sample decomposition before splitting). Enforce: features ≤ origin t (programmatic assert), scalers fit on train fold only, publication lags shifted (auction results t+1), roll-adjusted futures returns, **shuffled-target test on every model** — any "skill" on permuted targets = code leak, kill and fix.
2. **Yahoo API silent degradation** — `range=max` silently returns weekly data; must use explicit `period1/period2`. Also ToS-gray: fine for the model, never ship as a data product.
3. **Auction "discount" embeds carry** — the €0.86/t vs futures-open partly reflects spot-vs-Dec cost-of-carry. Strip with `S_t·(1 − r·τ_Dec)` before claiming alpha vs spot, or the demo number is inflated.
4. **Stale seasonality + wrong metric** — compliance deadline moved to 30 Sep in 2024 and MSR volume cuts hit each Sep 1 (August = half volumes): encode as calendar *features*, never learned seasonality. Judge on pinball/CRPS/coverage/QLIKE with DM-HLN + SPA/BH — RMSE-only wins are how noise ships.
5. **Synthetic data contamination** — the 91%-synthetic Climate-TRACE rows are **banned as price-model features** (real subset + EEA/EUTL only). And log every experiment including failures to `experiments.jsonl` — BH correction needs the true test count; dropping losers silently = p-hacking.