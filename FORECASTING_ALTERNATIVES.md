<!-- Auto-generated 2026-06-29 by a 12-agent multi-agent web-research workflow (8 research + 3 adversarial verify + 1 synthesis). All claims cite primary sources; the verification pass corrected several. -->

# Replacing Sybilion in CarbonEdge — Decision-Ready Report

*Synthesized from multi-angle research + adversarial fact-check, all dated 2026-06-29. Where the raw research and the verification pass disagreed, I trust the verification pass.*

## 1. Comparison matrix (strongest 9 candidates)

| Candidate | Type | Probabilistic / quantiles | Exogenous covariates | Driver / feature importance | Backtest | Hosted-API or self-host | License | Cost | Accuracy evidence | Fit (1-5) |
|---|---|---|---|---|---|---|---|---|---|---|
| **Nixtla TimeGPT / TimeGPT-2** | API (foundation) | ✅ arbitrary quantiles `[0.05…0.95]` + conformal intervals via `level=` | ✅ historical (`df`) + future (`X_df`), numeric + categorical | ✅ **`weights_x` + per-horizon SHAP `feature_contributions=True`** — only candidate with native per-horizon importance | ✅ built-in `cross_validation()` | Hosted REST/SDK (+ Azure "TimeGEN-1", enterprise self-host) | Proprietary (SDK Apache-2.0) | ⚠️ **Not public** — 30-day free trial, then sales-gated | Not on public GIFT-Eval (vendor benchmarks only); production-proven on finance/energy | **5** |
| **Amazon Chronos-2** | OSS foundation (self-host or AWS-hosted) | ✅ 21 quantiles q=0.01–0.99 (paper); user-configurable | ✅ past + known-future + categorical (no **static**) | ❌ native — derive via permutation/SHAP | ✅ via AutoGluon | Self-host (HF, ~478MB) or SageMaker JumpStart / AutoGluon-Cloud | **Apache-2.0** ✅ | Free weights; compute only | **#1 fev-bench SQL ~90–91% win**; GIFT-Eval WQL #1 single model; **live GIFT-Eval rank 25** (entries above are agentic ensembles) | **5** |
| **AutoGluon-TimeSeries (Chronos-2 backbone)** | OSS framework | ✅ quantile levels | ✅ known/past/static via covariate-regressor | ✅ **native `feature_importance()` (permutation)** — closest OSS analog to driver scores | ✅ built-in multi-window backtest | Self-host (pip) or SageMaker | Apache-2.0 ✅ | Free; compute only | Chronos-2 inside = #1 fev-bench covariate tasks | **5** |
| **Google TimesFM 2.5** | OSS foundation | ✅ via 30M quantile head, continuous to 1k horizon | ✅ via **XReg** bolt-on (`pip install timesfm[xreg]`) | ❌ | ➖ roll-your-own | Self-host (HF); also BigQuery ML | Apache-2.0 ✅ | Free; compute only | GIFT-Eval leader Sept-2025; **now live rank 32**; #3 fev-bench | **4** |
| **TabPFN-TS (Prior Labs)** | OSS + hosted client | ✅ quantiles + intervals | ✅ **known-future** (no past-dynamic / static) | ➖ tabular attribution tractable, not productized | ➖ self-managed | Hosted `tabpfn-client` (no GPU) or self-host | Apache-2.0 ✅ | Free weights; hosted free tier | Only covariate-using model topping parts of fev-bench; #7 SQL win 63%; live GIFT rank 68 | **4** |
| **PyTorch-Forecasting / TFT** (via Darts/NeuralForecast) | OSS model | ✅ `QuantileLoss` per horizon | ✅ static + past + known-future | ✅✅ **Variable-Selection-Network importance, per-horizon** — best architectural mirror of Sybilion | ➖ roll-your-own CV | Self-host only | MIT / Apache-2.0 ✅ | Free; needs GPU + training | Published SOTA interpretable model; FMs beat it on raw zero-shot accuracy | **4** |
| **Darts (unit8co)** | OSS library | ✅ quantiles/distributions + conformal wrapper | ✅ explicit `past_`/`future_covariates` | 🟡 SHAP + TFT/TiDE variable-selection | ✅ `historical_forecasts` / `backtest` | Self-host | Apache-2.0 ✅ | Free | Mature (9.4k★, v0.45.0 Jun-2026); reputation, no EUA bake-off | **5 (OSS integration)** |
| **Datadog Toto-2.0** | OSS foundation | ✅ Student-T mixture → quantiles (CRPS-headline) | ❌ weak / observability-tuned | ❌ | ➖ DIY | Self-host only (no inference provider) | Apache-2.0 ✅ | Free; compute only | Top CRPS among open models (paper); but **Toto-2.0-FnF is #3 live, not #1** (Cobra-Agent #1) | **2–3** |
| **Google Vertex AI Forecasting** | API (AutoML) | ✅ probabilistic-inference quantiles | ✅ available + past-only covariates | ✅ feature attributions | ✅ built-in | Hosted (GCP, heavy) | Proprietary | ✅ **Published**: training $21.252/node-hr, predictions $0.20/1k points | Strong TFT/AutoML lineage | **3.5** |

**Disqualified / weak:** Amazon Forecast (closed to new customers 2024-07-29 — [aws.amazon.com](https://aws.amazon.com/blogs/machine-learning/transition-your-amazon-forecast-usage-to-amazon-sagemaker-canvas/)); Moirai-2.0 (CC-BY-NC non-commercial **and** dropped covariates — [huggingface.co/Salesforce/moirai-2.0-R-small](https://huggingface.co/Salesforce/moirai-2.0-R-small), [arxiv 2511.11698](https://arxiv.org/html/2511.11698v1)); Granite-TTM (point-only, no quantiles); Lag-Llama / Sundial / MOMENT (no exogenous covariates); BigQuery ML ARIMA_PLUS_XREG (intervals only, must forecast regressors first).

---

## 2. Recommendation

### 🥇 #1 — Nixtla TimeGPT (TimeGPT-2)
**The closest feature-for-feature Sybilion replacement, and the lowest-effort migration.** It is the only candidate verified to match Sybilion's *entire output contract* in one hosted API call:
- **Full custom quantiles** p05–p95 via `quantiles=[0.05,…,0.95]` ([docs](https://www.nixtla.io/docs/forecasting/probabilistic/quantiles)).
- **Exogenous covariates** — historical + known-future, numeric + categorical, for policy-feature injection ([docs](https://www.nixtla.io/docs/capabilities-forecast-add_exogenous_variables)).
- **Per-horizon driver importance** — this is the decisive point. The adversarial pass **refuted** two research briefs that claimed TimeGPT lacks importance: it exposes BOTH `weights_x` (relative feature weights) AND `feature_contributions=True` → per-horizon SHAP values with a `ds` step column ([interpretability docs](https://www.nixtla.io/docs/forecasting/exogenous-variables/interpretability_with_shap)). No other hosted product has this.
- **Built-in backtest** via `cross_validation()` ([docs](https://www.nixtla.io/docs/forecasting/evaluation/cross_validation)).

**Why it wins:** CarbonEdge's pipeline already consumes quantile bands + driver importance + backtest metrics. TimeGPT maps onto all three with near-zero re-architecture. Every other option forces you to *rebuild* the driver-importance feature yourself.

**The one real risk (confirmed):** pricing is genuinely sales-gated — no public per-call figure exists anywhere ([subscription plans](https://www.nixtla.io/docs/introduction/timegpt_subscription_plans)). This is the same vendor-dependency/opacity that motivated leaving Sybilion. **Action: run the 30-day free trial and get a written quote (ask about the student/researcher 10k-calls/month-for-6-months tier) before committing.** If the quote is unacceptable, fall to the runner-up.

### 🥈 Runner-up / best open-source self-host — Amazon Chronos-2
**The resilient, license-clean, zero-lock-in choice — and your fallback if TimeGPT pricing disappoints.** Verified: **Apache-2.0** ([HF card](https://huggingface.co/amazon/chronos-2)), 21 quantiles covering p05–p95, native past + known-future + categorical covariates, and the **strongest single-model probabilistic accuracy** verified on the live boards — #1 on fev-bench SQL (~90–91% win) and top single model on GIFT-Eval WQL ([arxiv 2510.15821](https://arxiv.org/pdf/2510.15821); live [tsfm.ai/benchmarks/gift-eval](https://tsfm.ai/benchmarks/gift-eval), rank 25 — everything above it is an agentic ensemble, not a drop-in model). Free weights; runs ~300 forecasts/sec on one A10G, or CPU for a single series; optional hosted path via SageMaker JumpStart / AutoGluon-Cloud.

**Recommended packaging:** run Chronos-2 **inside AutoGluon-TimeSeries**, which adds the two things bare Chronos-2 lacks: a **built-in backtest** and **native `feature_importance()` (permutation over covariates)** — recovering ~80% of Sybilion's driver-importance value without bespoke code ([AutoGluon docs](https://auto.gluon.ai/dev/api/autogluon.timeseries.TimeSeriesPredictor.feature_importance.html)).

**Its only true gap vs Sybilion:** no native *per-horizon* importance and no *static* covariates. Permutation importance is per-feature-aggregate, not per-horizon; if per-horizon attribution is essential, layer in a TFT (below).

### Honorable mention for driver-importance purists — TFT
If reproducing Sybilion's **per-horizon** driver importance is the top priority, a **Temporal Fusion Transformer** (via Darts or NeuralForecast, both Apache/MIT) is the only OSS model whose Variable-Selection-Network gives per-variable *and* per-horizon importance natively ([arxiv 1912.09363](https://arxiv.org/abs/1912.09363)). Caveat: a 60-month series is thin for a transformer, you must train/host it, and FMs beat it on raw accuracy — so use it as a **driver-importance side-car**, not the primary engine.

---

## 3. Migration notes — mapping onto the existing pipeline

CarbonEdge consumes three Sybilion outputs (per CLAUDE.md and `carbonedge/sybilion_client.py`): **p05–p95 quantiles → CVaR optimizer**, **driver importance → driver filter/structural layers**, **backtest metrics → `--backtest-metrics`**. The replacement touches `carbonedge/sybilion_client.py` (request build + response parse) and the backend's `src/api/services/decision_adapter.py` / `src/engine/agent.py` bridge.

**If TimeGPT (recommended):**
| Sybilion output | TimeGPT equivalent | Migration |
|---|---|---|
| 19 quantiles p05–p95 per month | `forecast(df, h=6, freq='MS', quantiles=[0.05,0.10,…,0.95])` → one column per quantile | Rewrite the response parser to read `TimeGPT-q-XX` columns instead of Sybilion's quantile array. Same downstream shape. |
| Contextual **keywords** ("EU ETS reform", "CBAM") | **Not free-text** — must be **encoded as numeric/categorical covariates** in `X_df` (e.g. a CBAM-phase-in step feature, reform-event flag) | **This is the main thing LOST.** Sybilion ingested raw policy *keywords*; TimeGPT ingests engineered *features*. You must build a small keyword→feature encoder (event flags, phase-in ramps). Your existing `enhancement/` layers (EPU modulator, driver filter) already produce numeric signals — feed those as covariates. |
| Per-horizon driver importance | `feature_contributions=True` → per-`ds`-step SHAP DataFrame; plus `weights_x` | **GAINED back natively** — wire `feature_contributions` into the driver-filter/structural layers in place of Sybilion's scores. |
| Backtest accuracy | `cross_validation(df, h, n_windows, …)` | Replace the `--backtest-metrics` artifact source. |

**If Chronos-2 + AutoGluon (fallback/self-host):**
- Quantiles: `TimeSeriesPredictor(..., quantile_levels=[0.05,…,0.95])` → identical band consumption.
- Covariates: pass policy features via `known_covariates` (same keyword→feature encoding step as above).
- Driver importance: `predictor.feature_importance()` (permutation) — **per-feature aggregate, not per-horizon**; this is the partial loss vs Sybilion. Add a TFT side-car if per-horizon is required.
- Backtest: AutoGluon's built-in multi-window backtesting.

**Net vs Sybilion:**
- **Gained:** no grant-expiry cliff (Sybilion grant expires June 1 2026 per CLAUDE.md — already past); full p05–p95 on the EUA price forecast (CLAUDE.md notes the cached one is stale at only p10/p50/p90); with Chronos-2, permissive license + zero vendor lock-in + benchmark-leading accuracy.
- **Lost:** the **free-text keyword interface** — both replacements need policy keywords encoded as engineered covariates (one small adapter). With Chronos-2 specifically, you also lose *per-horizon* importance (permutation is aggregate) and *static* covariates.

---

## 4. Honest caveats & what remains unverified

- **TimeGPT dollar pricing — genuinely unknown.** No public per-call/seat figure exists; confirmed absent, not merely unfound. This is a real procurement risk — get a quote before building on it ([subscription plans](https://www.nixtla.io/docs/introduction/timegpt_subscription_plans)).
- **TimeGPT independent accuracy — unverified.** Base TimeGPT does **not** appear on the public GIFT-Eval leaderboard (the high-ranking `DeOSAlphaTimeGPTPredictor` is a third-party submission, not Nixtla's official model). Standing rests on Nixtla's own benchmarks, not an independent one.
- **No EUA/carbon-specific benchmark** exists for any candidate. All accuracy evidence is general (GIFT-Eval / fev-bench), not carbon-price-specific. Independent literature supports foundation models on monthly commodity/energy series, but no head-to-head on EUA.
- **Corrected benchmark numbers** (trust these over the raw briefs): Chronos-2 GIFT-Eval WQL is **81.9% win / 51.4% skill**, not the 79.8%/46.6% some briefs cited; fev-bench win rate is **~90–91%** (version-dependent), not a precise 91.4%; the "21 quantiles" figure is **paper-sourced**, not on the HF model card; the "Chronos-2 >90% vs Chronos-Bolt" figure is **unverified**; **Toto-2.0-FnF is #3 live (Cobra-Agent is #1), not #1** as its model card self-claims.
- **GIFT-Eval ranks are a 2026-06-29 snapshot** and shift weekly as agentic submissions land. The directional conclusion (Chronos-2 = strongest single covariate-capable FM) is robust; exact ranks are not.
- **Driver-importance parity is the universal weak point.** Only TimeGPT (SHAP, per-horizon) and TFT (VSN, per-horizon) reproduce Sybilion's per-horizon driver scores natively; everything else gives aggregate permutation/SHAP at best.

**Bottom line:** Go **TimeGPT** for a true drop-in (quantiles + per-horizon driver importance + backtest + covariates in one API) — *contingent on an acceptable pricing quote*. If pricing fails, go **Chronos-2 inside AutoGluon-TimeSeries** (Apache-2.0, self-host, benchmark-leading, built-in backtest + permutation importance), accepting a small keyword-encoding adapter and per-feature-aggregate (not per-horizon) importance. Either way, build one keyword→covariate encoder, because neither ingests Sybilion's raw policy keywords.