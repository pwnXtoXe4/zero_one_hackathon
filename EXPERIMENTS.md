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
| E-SYB-pilot | Sybilion battery pilot A (origin 2025-10, train 127 pts, backtest:false) | Sybilion skill upper-bound (battery) | CRPS 4.632 vs best naive (seasonal-m12) 4.523 → ratio 1.024; n=1 origin, NO inference — pilot only, no p-value | PENDING (no BH row — no test statistic at n=1; battery batch 2 decides) · **RESOLVED by Exp #3: battery FAIL at n=4 (ratio 1.116, p=0.791, UNDERPOWERED)** |
| E6a | PSY-flag conditional P(explosive episode within 21d) beats unconditional expanding base rate (Brier, walk-forward h=21, one-sided DM-HLN) | T-regime (E6, WHEN overlay) | Brier 0.0932 vs 0.1145 (−18.6%), p=2.45e-3, 265 OOS folds 2021-03..2026-04 | **PASS** G1/G2/G4 (full entry Exp #7); INCLUDE p=2.45e-3 in BH family · **Skeptic V-iter2: CONFIRMED as registered (exact fresh-code replication; survives BH m=68) with interpretation CORRECTED** — a PSY-free rolling-504d base rate already reaches ratio 0.892 vs the expanding base; m1 vs rolling base = 0.913, p=0.14 (n.s.); on the 262 unflagged origins the rolling base rate slightly BEATS m1 — incremental PSY signal beyond recency is unproven |
| E6b | PSY+FOCuS 4-bucket conditional beats expanding base rate (Brier) | T-regime (E6) | Brier 0.0968 vs 0.1145 (−15.4%), p=2.55e-2 | PASS raw but DOMINATED (worse than E6a's PSY-only model); raw p in BH family · **Skeptic V-iter2: replicates exactly but DROPS at full-family BH m=68** |
| E6c | FOCuS adds information over PSY alone (4-bucket vs 2-bucket, Brier) | T-regime (E6) | ratio 1.039 (m2 WORSE than m1), p=0.855 | FAIL; raw p in BH family |
| E6d | Onset leg: among days with no flag in last 21d, cv90 warn level beats eligible-day base rate (Brier) | T-regime (E6) | Brier 0.0947 vs 0.1024 (−7.6%), p=4.16e-2, 238 folds, only 27 OOS onsets / 7 warn-at-origin | MARGINAL raw pass (underpowered as pre-registered); raw p in BH family · **Skeptic V-iter2: replicates exactly; falls at full-family BH m=68** |
| E2a | h=1 HAR-RV beats EWMA(0.94) on QLIKE, walk-forward, one-sided DM-HLN (370 OOS folds) | T-vol (E2) | QLIKE ratio 1.0173, p=0.802 | FAIL (worse than EWMA); raw p in BH family (full entry Exp #4) |
| E2b | h=1 HAR-RV beats roll21 hist-var | T-vol (E2) | ratio 1.0001, p=0.502 | FAIL; raw p in BH family |
| E2c | h=1 GARCH(1,1) beats EWMA(0.94) | T-vol (E2) | ratio 0.9921, p=0.265 | FAIL (effect also < 2%); raw p in BH family |
| E2d | h=1 GARCH(1,1) beats roll21 | T-vol (E2) | ratio 0.9754, p=0.0748 | FAIL; raw p in BH family |
| E2e | h=1 EGARCH beats EWMA(0.94) | T-vol (E2) | ratio 0.9990, p=0.476 | FAIL; raw p in BH family |
| E2f | h=1 EGARCH beats roll21 | T-vol (E2) | ratio 0.9821, p=0.182 | FAIL; raw p in BH family |
| E2g | h=1 GJR beats EWMA(0.94) | T-vol (E2) | ratio 0.9941, p=0.321 | FAIL; raw p in BH family |
| E2h | h=1 GJR beats roll21 | T-vol (E2) | ratio 0.9773, p=0.0918 | FAIL; raw p in BH family |
| E2i | h=5 HAR-RV beats EWMA(0.94) (369 folds) | T-vol (E2) | ratio 1.0228, p=0.591 | FAIL (worse than EWMA); raw p in BH family |
| E2j | h=5 HAR-RV beats roll21 | T-vol (E2) | ratio 0.9332, p=0.229 | FAIL; raw p in BH family |
| E2k | h=5 GARCH(1,1) beats EWMA(0.94) | T-vol (E2) | ratio 0.9703, p=0.244 | FAIL; raw p in BH family |
| E2l | h=5 GARCH(1,1) beats roll21 | T-vol (E2) | ratio 0.8852 (−11.5%), p=7.93e-3 | **PASS raw + G4 ✓** (halves +16.9%/+0.3%, chunks 5/8, dist-t no flip); provisionally survives BH q=0.10 at current m=35; INCLUDE in BH family · **Skeptic V-iter2: CONFIRMED** (independent refit + hand DM exact); SURVIVES full-family BH m=68 |
| E2m | h=5 EGARCH beats EWMA(0.94) | T-vol (E2) | ratio 0.9950, p=0.466 | FAIL; raw p in BH family |
| E2n | h=5 EGARCH beats roll21 | T-vol (E2) | ratio 0.9077, p=0.0503 | FAIL (borderline; the non-deterministic first run gave p=0.0438 — the pinned deterministic rerun decides; see Exp #4 lesson 1); raw p in BH family |
| E2o | h=5 GJR beats EWMA(0.94) | T-vol (E2) | ratio 0.9725, p=0.259 | FAIL; raw p in BH family |
| E2p | h=5 GJR beats roll21 | T-vol (E2) | ratio 0.8873 (−11.3%), p=8.11e-3 | **PASS raw + G4 ✓** (halves +16.4%/+0.6%, chunks 5/8, dist-t no flip); provisionally survives BH q=0.10 at m=35; INCLUDE in BH family · **Skeptic V-iter2: CONFIRMED** (independent refit + hand DM exact); SURVIVES full-family BH m=68 |
| E2q | h=21 HAR-RV beats EWMA(0.94) (366 folds) | T-vol (E2) | ratio 0.9400, p=0.400 | FAIL; raw p in BH family |
| E2r | h=21 HAR-RV beats roll21 | T-vol (E2) | ratio 0.7505, p=0.139 | FAIL; raw p in BH family |
| E2s | h=21 GARCH(1,1) beats EWMA(0.94) | T-vol (E2) | ratio 0.9099, p=0.224 | FAIL (largest vs-EWMA effect −9.0%, insignificant; tight-lag diagnostic p=0.224 — not a HAC-power artifact); raw p in BH family |
| E2t | h=21 GARCH(1,1) beats roll21 | T-vol (E2) | ratio 0.7264 (−27.4%), p=0.0246 | **PASS raw + G4 ✓**; provisionally survives BH q=0.10 at current m=35 (machine-checked; borderline — can drop if family grows); INCLUDE in BH family · **Skeptic V-iter2: numbers CONFIRMED but G3 now FAIL — DROPS at full-family BH m=68 (q=0.10); the flagged borderline risk materialized** |
| E2u | h=21 EGARCH beats EWMA(0.94) | T-vol (E2) | ratio 0.9430, p=0.368 | FAIL; raw p in BH family |
| E2v | h=21 EGARCH beats roll21 | T-vol (E2) | ratio 0.7529, p=0.0852 | FAIL; raw p in BH family |
| E2w | h=21 GJR beats EWMA(0.94) | T-vol (E2) | ratio 0.9146, p=0.235 | FAIL; raw p in BH family |
| E2x | h=21 GJR beats roll21 | T-vol (E2) | ratio 0.7301 (−27.0%), p=0.0250 | **PASS raw + G4 ✓**; provisionally survives BH q=0.10 at current m=35 (machine-checked; borderline — can drop if family grows); INCLUDE in BH family · **Skeptic V-iter2: numbers CONFIRMED but G3 now FAIL — DROPS at full-family BH m=68 (q=0.10)** |
| E4a | Daily AutoARIMA beats RW-drift-log Gaussian bands on CRPS, h=1 (370 OOS folds, one-sided DM-HLN) | T-bands floor (E4) | CRPS ratio 1.0382, p=0.970 | FAIL (worse than naive bands); raw p in BH family (full entry Exp #5) |
| E4b | Daily AutoARIMA h=5 (369 folds) | T-bands floor (E4) | ratio 1.0284, p=0.947 | FAIL; raw p in BH family |
| E4c | Daily AutoARIMA h=21 (366 folds) | T-bands floor (E4) | ratio 0.9893, p=0.346 | FAIL; raw p in BH family |
| E4d | Daily AutoETS beats RW-drift-log on CRPS, h=1 | T-bands floor (E4) | ratio 1.0009, p=0.579 | FAIL; raw p in BH family |
| E4e | Daily AutoETS h=5 | T-bands floor (E4) | ratio 0.9931, p=0.135 | FAIL (effect < 2%); raw p in BH family |
| E4f | Daily AutoETS h=21 | T-bands floor (E4) | ratio 0.9760, p=0.0891 | FAIL raw (closest classical; holds the h=21 mean-CRPS floor 3.6201 but not significant); raw p in BH family |
| E4g | Daily AutoTheta beats RW-drift-log on CRPS, h=1 | T-bands floor (E4) | ratio 1.0255, p=0.967 | FAIL; raw p in BH family |
| E4h | Daily AutoTheta h=5 | T-bands floor (E4) | ratio 1.0311, p=0.967 | FAIL; raw p in BH family |
| E4i | Daily AutoTheta h=21 | T-bands floor (E4) | ratio 0.9907, p=0.379 | FAIL; raw p in BH family |
| E4j | ARIMAX (log gas/coal/Brent, lag 21 trading days) beats plain AutoARIMA on identical X-subsample folds, h=1 (221 folds) | T-bands floor (E4) | ratio 1.0133, p=0.902 | FAIL (covariates add nothing); raw p in BH family |
| E4k | ARIMAX vs plain AutoARIMA, h=5 (220 folds) | T-bands floor (E4) | ratio 1.0023, p=0.592 | FAIL; raw p in BH family |
| E4l | ARIMAX vs plain AutoARIMA, h=21 (217 folds) | T-bands floor (E4) | ratio 0.9927, p=0.364 | FAIL; raw p in BH family |
| E4m | Monthly AutoARIMA beats RW-drift-log on CRPS, h=1 (74 folds, confirmatory) | T-bands floor (E4, monthly) | ratio 1.1143, p=0.994 | FAIL; raw p in BH family |
| E4n | Monthly AutoARIMA h=3 (72 folds) | T-bands floor (E4, monthly) | ratio 1.0234, p=0.640 | FAIL; raw p in BH family |
| E4o | Monthly AutoARIMA h=6 (69 folds) | T-bands floor (E4, monthly) | ratio 0.9724, p=0.410 | FAIL; raw p in BH family |
| E4p | Monthly AutoETS h=1 | T-bands floor (E4, monthly) | ratio 0.9942, p=0.412 | FAIL; raw p in BH family |
| E4q | Monthly AutoETS h=3 | T-bands floor (E4, monthly) | ratio 0.9531, p=0.220 | FAIL; raw p in BH family |
| E4r | Monthly AutoETS h=6 | T-bands floor (E4, monthly) | ratio 0.9020, p=0.226 | FAIL; raw p in BH family |
| E4s | Monthly AutoTheta h=1 | T-bands floor (E4, monthly) | ratio 1.0273, p=0.790 | FAIL; raw p in BH family |
| E4t | Monthly AutoTheta h=3 | T-bands floor (E4, monthly) | ratio 0.9364, p=0.180 | FAIL; raw p in BH family |
| E4u | Monthly AutoTheta h=6 | T-bands floor (E4, monthly) | ratio 0.8662, p=0.159 | FAIL (largest monthly effect −13.4%, n=69 underpowered); raw p in BH family |
| E3a | Chronos-2 zero-shot beats RW-drift-log Gaussian bands on CRPS, daily h=1 (370 OOS folds, one-sided DM-HLN) | T-bands (E3) | CRPS ratio 1.0204, p=0.811 | FAIL (worse than naive bands); raw p in BH family (full entry Exp #6) |
| E3b | Chronos-2 zero-shot vs RW-drift-log, h=5 (369 folds) | T-bands (E3) | ratio 0.9986, p=0.470 | FAIL; raw p in BH family |
| E3c | Chronos-2 zero-shot vs RW-drift-log, h=21 (366 folds) | T-bands (E3) | ratio 0.9751 (−2.5%), p=0.204 | FAIL (clears the 2% effect floor but insignificant; halves 1.004/0.951 — H1-negative); raw p in BH family |
| E3d | Chronos-2 zero-shot vs AutoETS (best classical), h=1 | T-bands (E3) | ratio 1.0195, p=0.803 | FAIL; raw p in BH family |
| E3e | Chronos-2 zero-shot vs AutoETS (floor holder), h=5 — E5-unlock row | T-bands (E3) | ratio 1.0056, p=0.640 | FAIL; raw p in BH family |
| E3f | Chronos-2 zero-shot vs AutoETS (floor holder), h=21 — E5-unlock row | T-bands (E3) | ratio 0.9991, p=0.483 | FAIL; raw p in BH family |
| E3g | Split-conformal RW bands beat Gaussian RW-drift-log bands on CRPS, h=1 | T-bands (E3) | ratio 0.9907 (−0.93%), p=7.05e-3 | significant raw BUT effect < 2% G2 min-effect floor ⇒ NOT claimed (noise-mining guard); raw p in BH family · **Skeptic V-iter2: CONFIRMED (fresh conformal recompute pointwise-exact, calibration train-only); survives BH m=68 but stays UNCLAIMED per the pre-registered effect floor** |
| E3h | Split-conformal RW bands vs RW-drift-log, h=5 | T-bands (E3) | ratio 0.9900 (−1.00%), p=2.87e-3 | significant raw BUT effect < 2% ⇒ NOT claimed; raw p in BH family · **Skeptic V-iter2: CONFIRMED; survives BH m=68 but stays UNCLAIMED per the pre-registered effect floor** |
| E3i | Split-conformal RW bands vs RW-drift-log, h=21 | T-bands (E3) | ratio 0.9889 (−1.1%), p=0.061 | FAIL; raw p in BH family |
| E3j | Chronos-2 past-only covariates (gas/coal/Brent/power) beat own zero-shot on identical subsample folds, h=1 (221 folds) | T-bands (E3) | ratio 1.0474, p=0.965 | FAIL (covariates actively HURT at h=1); raw p in BH family |
| E3k | Chronos-2 covariates vs own zero-shot, h=5 (220 folds) | T-bands (E3) | ratio 0.9968, p=0.407 | FAIL; raw p in BH family |
| E3l | Chronos-2 covariates vs own zero-shot, h=21 (217 folds) | T-bands (E3) | ratio 0.9903, p=0.260 | FAIL; raw p in BH family |
| E-SYB-a | Sybilion battery (n=4 feasible origins 2025-08/09/10/11, h=6, 24 pointwise scores): pooled pointwise CRPS DM vs best pre-committed naive baseline | Sybilion skill (rule 9, E-SYB) | CRPS 5.248 vs seasonal_naive_m12 4.705, ratio **1.1156** (+11.6% WORSE), p=0.791 (T=24, NW-HAC lag 6, HLN) | **FAIL** (UNDERPOWERED n=4 — API recency rule made the 12-origin floor unreachable, Exp #3a; PASS would have been upper-bound-only, FAIL conclusive); raw p in BH family (full entry Exp #3) · **Skeptic V-iter3: CONFIRMED** (fresh-code rebuild: artifact forecast months == origin+1..+6 on all 4 origins, realized == validated series, Sybilion + all-4-baseline CRPS pointwise-exact incl. GARCH refit; pooled DM p=0.7909 exact; HAC-lag 12/23 sensitivity p=0.79/0.84 — FAIL stands) |
| E-SYB-b | Battery secondary: per-origin mean-CRPS DM (pre-registered secondary inference) | Sybilion skill (E-SYB) | NOT COMPUTABLE — HLN requires h < T (h=6, T=4); failure mode pre-documented in the exp003 registration | enters BH as NaN (counts toward m=70, never rejects — eval.py convention) · **Skeptic V-iter3: CONFIRMED** (h=6 ≥ T=4 violates the HLN h<T precondition; eval.py raises exactly as pre-documented) |
| T5a | EUTL deficit bands: pooled empirical-ratio persistence bands (m1) coverage-calibrated — cov80 ∈ [0.72,0.88] AND cov90 ∈ [0.85,0.95] pooled over 95,260 OOS installation-years 2014–2023 | T5 (E7, WHAT axis) | cov80 = **0.8020**, cov90 = **0.9041**; per-year cov80 range 0.759–0.827, cov90 0.873–0.920 (every single year in-band) | **PASS (calibration gate — no BH p-value, exp006 coverage-gate convention)** (full entry Exp #10) · **Skeptic V-iter3: CONFIRMED** (full fresh rebuild from raw parquet, n=95,260 exact; cov80 0.8020 / cov90 0.9041 exact; every year in-band incl. 2021) |
| T5b | fa-aware persistence (ve(T−1) − fa(T)) beats naive net persistence (net(T−1)) on pooled net MAE — quantifies the DETERMINISTIC allocation-schedule component | T5 (WHAT axis) | MAE 27,208 vs 29,270 t (ratio 0.9296, −7.0%), p=0.0250 (year-clustered DM-HLN, T=10, lag 0), 9/10 years | raw PASS but **falls at full-family BH m=74 (adj p=0.135)** — NOT booked as a statistical claim; the −7.0% is ARITHMETIC (published allocation tables), valid without inference; raw p in BH family · **Skeptic V-iter3: CONFIRMED** (fresh rebuild p=0.02495 exact, 9/10 years; stays arithmetic-only) |
| T5c | sector-trend naive (ve(T−1)·g_sector) beats fa-aware persistence on pooled net MAE | T5 (WHAT axis) | MAE 28,445 vs 27,208 (ratio 1.0454 — WORSE), p=0.877, wins 2/10 years | FAIL (4th independent confirmation that cross-sectional/aggregate features add nothing — after E1c/d, E4j–l, E3j–l); raw p in BH family · **Skeptic V-iter3: CONFIRMED (FAIL stands; fresh sector-growth rebuild exact)** |
| T5d | pooled empirical-ratio bands (m1) beat log-Gaussian persistence bands (m0) on pooled CRPS | T5 (WHAT axis) | CRPS 23,040 vs 40,106 t (ratio **0.5745**, −42.6%), p=2.87e-9 (year-clustered DM-HLN, T=10), 10/10 years | **PASS G1/G2/G4; survives BH m=74 (adj p=2.1e-7)**; INCLUDE p=2.87e-9 in BH family (full entry Exp #10) · **Skeptic V-iter3: CONFIRMED** (fresh rebuild ratio 0.5745, p=2.87e-9 exact, 10/10 years) |
| T5e | size-conditional ratio quantiles (m2, buckets 10kt/100kt) beat pooled quantiles (m1) on pooled CRPS | T5 (WHAT axis) | CRPS 21,929 vs 23,040 (ratio **0.9518**, −4.8%), p=2.37e-4, 10/10 years; bucket-cut steps 5k/50k and 20k/200k no flip; shuffled-bucket control ratio 1.0003 (skill vanishes) | **PASS G1/G2/G4; survives BH m=74 (adj p=4.4e-3)**; INCLUDE p=2.37e-4 in BH family · **Skeptic V-iter3: CONFIRMED** (ratio 0.9518, p=2.37e-4 exact; shuffled-bucket control also vanishes at a DIFFERENT seed — ratio 1.0002 @seed 999, i.e. not a seed artifact) |
| E8a | E1g avoidance rule under REAL 3M-Euribor carry (closes the Skeptic V-E1 50 bp ambiguity): "roll20 < −0.1% ⇒ auction, else secondary" beats always-secondary @ prior-day Euribor-carry-adjusted settle, fee 0.05 | T-auction economic (G5-A) | **+0.1058 EUR/t** over 837 OOS auctions (per-part +0.1971, win 0.60), p=4.01e-5; realized Euribor−DFR spread mean **−0.8 bp** (median −1.6; the +50 bp stress never materialized) | **PASS; survives BH m=79 (adj p=9.2e-4)** · conservative cell fee 0.20: **+0.0253, p=0.170 n.s.** — quote beside any headline (full entry Exp #8) · **Skeptic V-iter3: CONFIRMED** (independent folds/roll20/Euribor-strip/prior-day rebuild: +0.105751, p=4.007e-5 exact; Euribor month-M−1 strictly prior asserted on all 837 folds; realized spread −0.84 bp exact) |
| E8b | same rule beats ALWAYS-AUCTION under real Euribor carry (assumption-robust avoidance leg) | T-auction economic (G5-A) | +0.2640 EUR/t vs always-auction (which is itself −0.1582 vs secondary), p=2.20e-16; at fee 0.20 the avoidance savings grow to +0.3335, p=2.3e-23 | **PASS; survives BH m=79 (adj p≈1.7e-14)**; robust in every grid cell — the avoidance framing IS the claim · **Skeptic V-iter3: CONFIRMED** (+0.2640, p=2.205e-16 exact; conservative-cell growth to +0.3335/p=2.3e-23 reproduced) |
| E8c | window-level (hardening plans, n=41): rule-execution beats always-auction-execution of the same plan | T-auction economic (G5-A, window) | +0.2071 EUR/t (+0.276% pooled), win 0.29 (episodic — wins concentrate in premium regimes), p=0.0844 | FAIL raw at 0.05 (UNDERPOWERED n=41 as pre-registered; auction-level E8b carries the inference); raw p in BH family · **Skeptic V-iter3: CONFIRMED** (fresh window-execution rebuild exact) |
| E8d | window-level: rule-execution beats always-secondary-execution of the same plan | T-auction economic (G5-A, window) | +0.1677 EUR/t (+0.224% pooled), win 0.59, p=9.19e-3; halves +0.265/+0.075 both positive | raw PASS, survives BH m=79 (adj p=0.0558) BUT n=41 ⇒ window-level support for E8a, not a standalone claim · **Skeptic V-iter3: CONFIRMED** (fresh p=9.19e-3 exact) |
| E8e | window-level G5(a): rule-executed hardening plan beats buy-now-100% on realized cost | T-auction economic (G5-A, window) | **−0.4421 EUR/t (−0.595% pooled), p=0.817** — timing layer drags: only 4/41 plans deviate from buy-now and they cost −0.61 EUR/t net (LUMP_BACK 2024-02 alone −14.74); on the 37 identical-schedule windows the overlay beats buy-now +0.0796, win 0.595 | **FAIL — G5(a) not passed for the composed plan** (expected: naive WHEN layer is known no-skill); G5(b) CVaR95 PASSES (rule 89.52 ≤ buy-now 89.59); raw p in BH family · **Skeptic V-iter3: number CONFIRMED (−0.4421, p=0.8171 exact), decomposition CORRECTED** — **6/41** windows deviate from buy-now by SCHEDULE, not 4/41 (2 'LUMP_SUM'-labeled plans execute 100% at h1: 2024-04/2024-05); timing −0.610 splits −0.520 (4 labeled windows) + −0.090 (2 hidden); overlay-only on the **35** truly schedule-identical windows is **+0.1815 EUR/t, win 0.600** — the quoted +0.0796/0.595 was DILUTED by the 2 mislabeled deferral windows (correction favors the overlay; registered rows unchanged) |
| G5base | Base agent (static trailing-24m Gaussian band feed) beats buy-now-100% on realized cost/t — backtest_e2e grid (23 windows 2020-04..2025-10), hardening uncovered-tons semantics | G5 economic gate (Exp #9) | −0.427 EUR/t (−0.65% pooled), win 0/23, p=0.933 (DM-HLN one-sided, lag 1) | FAIL — reconfirms Exp #0 ground truth on the e2e grid; raw p in BH family · **Skeptic V-iter3: all 9 exp009 rows CONFIRMED** (grid independently re-derived = the full 23-window set, NO selection; buy-now arm == raw monthly closes 0-diff; B/C_ewma/C_conf/BC arm-identity verified; base differs on exactly {2024-01, 2024-04}; fresh DM reproduces every p; 0-flag origins cross-checked against the exp007 episode dating — 0/23 origins fall inside any cv95 episode) |
| G5Ba | G5-B: recency-modulated + RED-latch regime overlay beats buy-now-100% | G5 (Exp #9, WHEN overlay) | −0.180 EUR/t, win 0/23, p=0.846; **RED latch fired 0/23** (0 PSY flags at the 23 quarterly month-end origins; 6.99% daily flag rate ⇒ E[hits]≈1.6, got 0 — within chance; the flagged power problem at its worst) | FAIL; raw p in BH family |
| G5Bb | G5-B overlay beats the unmodified base agent | G5 (Exp #9) | +0.247 EUR/t, p=0.152 (2/23 windows flipped to all-spot, avoiding base's 2024 deferral losses) | FAIL (n.s.); raw p in BH family |
| G5Ca | G5-C: EWMA(0.94)-variance band feed beats buy-now-100% | G5 (Exp #9, sizing wiring QA) | −0.180 EUR/t, p=0.846 | FAIL; raw p in BH family (arm decisions identical to G5Ba arm) |
| G5Cb | G5-C: EWMA(0.94) band feed beats the static band feed | G5 (Exp #9) | +0.247 EUR/t, p=0.152; CVaR95 identical (89.808) | FAIL (n.s.); raw p in BH family |
| G5Cc | G5-C: split-conformal RW band feed beats buy-now-100% | G5 (Exp #9) | −0.180 EUR/t, p=0.846 | FAIL; raw p in BH family (identical decisions) |
| G5Cd | G5-C: split-conformal RW band feed beats the static band feed | G5 (Exp #9) | +0.247 EUR/t, p=0.152 | FAIL (n.s.); raw p in BH family |
| G5BCa | Composed system (conformal band feed + recency/latch overlay) beats buy-now-100% | G5 (Exp #9, composition) | −0.180 EUR/t, win 0/23, p=0.846 | FAIL; raw p in BH family (identical decisions) |
| G5BCb | Composed system beats the unmodified base agent | G5 (Exp #9) | +0.247 EUR/t, p=0.152 | FAIL (n.s.); raw p in BH family · the 4 vs-buy-now and the 4 vs-base Exp-#9 rows are numerically identical (all four modified arms produced identical decisions on all 23 windows — see Exp #9 QA finding); all 9 pre-registered rows kept in the family (conservative) |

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

---

## Exp #7 — regime-overlay (E6, WHEN axis)          [status: PASS — E6a PSY monitor; FOCuS adds nothing (E6c FAIL)]

*(Iteration-2b task, 2026-07-05. Pre-registered in `experiments.jsonl` before the run (line "E6/exp007 REGISTERED"); script `moonshot/experiments/exp007_regime_overlay.py` (written by the killed iteration-2 session, reviewed against spec + eval.py, one addition: validated-era subset sensitivity + pointwise per-fold dump) → `exp007_results.json` + `exp007_stdout.log`.)*

**Hypothesis:** A real-time PSY/BSADF explosivity monitor on daily EUA log settle (+ the existing FOCuS changepoint layer) produces conditional probability forecasts of "explosive day within the next 21 trading days" that beat the unconditional expanding base rate on Brier, walk-forward.

**Target:** T-regime (E6 in RESEARCH_INPUTS §1) — WHEN-gate **overlay**, explicitly NOT price alpha (prior: dating replicated in literature, overlay value MED).

**Data (provenance — REAL):** `data/moonshot/daily_drivers.parquet::eua_settle` (Infra D2; real exchange futures CSV, 2,848 trading days 2015-04-30..2026-05-29; CO2.L return-corr 0.961 from 2021-10). Honesty note vs the pre-registration: the first OOS origin lands **2021-03-04**, i.e. **33 of 265 folds predate the 2021-10-18 CO2.L-validated window** — the pre-registration's "all inferential folds in the validated era" was optimistic. Mitigation: validated-era subset (origins ≥ 2021-10-18, n=232) run as a registered sensitivity → **p=8.44e-3, ratio 0.815** — conclusion unchanged. Pre-2021 data feeds flags/labels only descriptively and as training history.

**Model + config (all real-time by construction):**
- **PSY leg:** endpoint statistic BSADF_t = sup over admissible starts of the right-tailed ADF t-stat (0 lags, intercept) on log settle over a **rolling 504-day tail** (hardening PSY_TAIL convention); min sub-window = PSY-2015 r0 rule = 45. Vectorised kernel is an exact port of `carbonedge.enhancement.psy_bubble._right_tailed_adf` (G1 cross-check max|diff| = 2.1e-11 over 200 random sub-windows). Critical values: 2,000-sim pure-RW Monte-Carlo of the same endpoint statistic, seed 42 → cv90/95/99 = 0.316/0.633/1.156. **flag_t = BSADF_t > cv95** (primary).
- **FOCuS leg:** `carbonedge.regime_detector.FocusDetector` (changepoint_online NPFocus), daily config threshold 5.0, return_window 5, min_obs 60, cooldown 21; `focus_recent_t` = trigger within last 21 trading days. **Fired exactly once in 11 years (2022-03-14, war crash)** — see E6c verdict.
- **Label:** Y_t = 1 iff any flag in (t, t+21]; each flag_s uses data ≤ s only, so Y_t resolves exactly at the eval-module test index t+21.
- **Models:** bucket-conditional frequencies with Laplace (k+1)/(n+2), fit on the embargoed history s ≤ origin−21 only. base = unconditional expanding base rate (baseline, computed on identical splits FIRST); m1 = P(Y|flag_t); m2 = P(Y|flag_t, focus_recent_t); onset leg = among days with no flag in last 21d, condition on cv90 warn. Deterministic persistence (p = flag_t) reported descriptively only (Brier 0.1019, no test).

**Decision-time discipline:** `moonshot/eval.py::daily_splits` (expanding, min_train=1000, step=5, h=21, purge/embargo=21) → **265 OOS folds, origins 2021-03-04..2026-04-24**; `assert_features_at_origin` per fold; DM = one-sided NW-HAC(lag 20)+HLN on pointwise Brier (lag 20 in *fold* units where folds are 5 days apart — over-conservative relative to the ≤4-fold label overlap, accepted).

**Metrics (primary cv95/tail504; OOS outcome rate 0.113, flagged-at-origin rate 1.1%):**

| Leg | Brier | vs | ratio | p (one-sided DM-HLN) | Verdict |
|---|---:|---:|---:|---:|---|
| base (expanding rate) | 0.1145 | — | — | — | baseline |
| **E6a: m1 = P(Y\|PSY flag)** | **0.0932** | 0.1145 | **0.814** | **2.45e-3** | **PASS (−18.6%)** |
| E6b: m2 = P(Y\|PSY, FOCuS) | 0.0968 | 0.1145 | 0.846 | 2.55e-2 | pass raw, dominated by m1 |
| E6c: m2 vs m1 | 0.0968 | 0.0932 | 1.039 | 0.855 | **FAIL — FOCuS adds nothing** |
| E6d: onset (cv90 warn, eligible days) | 0.0947 | 0.1024 | 0.924 | 4.16e-2 | marginal; 27 onsets, 7 warns — underpowered as pre-registered |

**Gates:**
- **G1 ✓** — kernel cross-check 2.1e-11; online spot-check (BSADF from truncated series) max|diff| = 0.0; shuffled-label control: m1 skill vanishes exactly (ratio 1.0002, p=0.562); no NaN forecasts; splits self-validate.
- **G2 ✓** — Brier ratio 0.814 ≪ 0.98, 265 ≥ 100 folds, effect −18.6% ≥ 2%.
- **G3 (raw) ✓ pending BH** — p=2.45e-3 one-sided; enters the end-of-night BH q=0.10 family with E6b/E6c/E6d raw p's.
- **G4 ✓** — halves positive both: H1 (2021-03..2023-09) +12.8%, H2 (2023-09..2026-04) +27.2%; 8-chunk win-rate 6/8 = 0.75 ≥ 0.55; hyperparameter steps don't flip sign: cv90 ratio 0.835 (p=5.37e-3), cv99 0.890 (p=2.96e-3), tail=252 with own bootstrap cv 0.907 (p=1.71e-2); validated-era subset 0.815 (p=8.44e-3).
- **G5 — DESIGN ONLY this iteration (per task spec).** Hook: map flag@cv95 → RED and cv90 → YELLOW in the existing regime layer (`carbonedge/enhancement/regime_enhancer.py`); during **upward** explosivity cap the per-window discretionary buy fraction (delay), on flag-clear after a **downward** episode front-load — the direction check (sign of trailing 21d return) is mandatory because BSADF is direction-blind (see dating below: 5 of 12 episodes are crashes). Economic run must use `src/backtest_e2e.py` windows vs buy-now-100% under **hardening cost semantics (uncovered-tons charge; worktree `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro`)**, gates G5(a)–(c). NOT run now, deliberately: flags sit at origin on only 1.1% of OOS folds (3 of 265), so a gated backtest would decide on ~3 windows — underpowered by construction; revisit when combined with E2 vol sizing or on a live flag.

**Descriptive episode dating (cv95, gap-merge 5d; direction = settle move from 21d pre-start to episode end):** 2017-09 (+32%), 2018-01 (+19%), 2018-02 (+28%), **2018-03-07..2018-10-12 (156d, max BSADF 2.77, +159%)** — reproduces the replicated "explosivity from Mar 2018" dating; 2020-03 COVID crash (max BSADF **5.11**, −34%); 2020-07 (+32%); **2021-05-10..17 (+29%) and 2021-12-02..08 (+47%)** — the 2021 bull episodes are caught but only briefly (6d/2d), weaker than the literature's extended 2021 dating; 2022-03 war crash (−40%); 2022-09 (−25%); 2024-02 slide to €54 (−20%); 2026-02 (−24%). **7 up-episodes, 5 crash-episodes → the endpoint BSADF on demeaned log prices flags accelerating moves in BOTH directions** — fine for a "get cautious" WHEN-gate, but any bubble-specific claim needs the direction filter.

**Skeptic verdict:** The Brier skill is real and stable but its content is humbler than "bubble prediction": ~99% of OOS origins are unflagged, where m1's value is *suppressing* the inflated expanding base rate (which carries the 2018 flag density forward into the quieter 2021+ era) — calibration flag=0: mean pred 0.137 vs outcome 0.103, base ≈ 0.15–0.19. The flag=1 cell is n=3 (all continued; pred 0.96, outcome 1.0) — persistence, not foresight. The genuinely valuable question — onset prediction — is only marginal (E6d p=0.042 on 27 events) and would not survive a strict multiplicity stance alone. FOCuS in its daily configuration is inert (1 trigger/11y) — E6c's FAIL is a verdict on this config, not on changepoint detection generally. DM lag choice is over-conservative (favors the null), so the PASS is not a HAC artifact. Ship as: regime-conditional probability re-weighting + episode-persistence signal for the WHEN gate; do NOT market as a bubble early-warning system.

**Wall-time:** compute <1 min (BSADF vectorised, 0.5 s per frame + 2×2,000-sim bootstrap); iteration-2b review+fix+run+entry ≈ 35 min.

**Lesson → next action:**
1. The overlay is cheap (settle series only) and gate-stable — wire flag@cv95 + direction sign into the regime layer as a YELLOW/RED modifier; leave the Laplace conditional probabilities as the band-width modulator.
2. Do not spend more iterations on FOCuS at daily frequency without retuning (threshold/window); as configured it is dead weight (E6c).
3. Onset prediction is where new information would matter; 27 events is the binding constraint — no amount of modeling fixes n. Park E6d unless a longer panel appears.
4. End-of-night: E6a/E6b/E6c/E6d raw p's are in the ledger for the BH q=0.10 pass.

---

## Exp #3a — sybilion-pilotB          [status: KILLED — API-infeasible, 0c spent]

*(Iteration-2b TASK S STEP 1, 2026-07-05 08:05–08:20 UTC. Recovery + fresh-submit attempt for origin 2021-01, train = `eu_ets_monthly_prices.json` truncated at 2021-01 (70 pts), h=6.)*

**Recovery finding:** the 02:07 UTC `batch_start` for origin 2021-01 in `moonshot/sybilion_battery_spend_log.jsonl` was NOT followed by a server-side job. `GET /api/v1/jobs` (limit 20): newest job = pilot A (`60b5fc45`, created 01:01:36Z, settled 411c). Balance 8,311c == the 02:07 batch_start value ⇒ the iteration-2 session died after logging `batch_start` but BEFORE submitting. Nothing was paid, nothing to harvest.

**Fresh-submit finding (the substantive result):** submission is now **impossible** — `POST https://api.sybilion.dev/api/v1/forecasts` rejects the request with HTTP 422:
`{"error":"validation_failed","details":[{"field":"timeseries","message":"timeseries last data point (2021-01-01) is more than 1 year old; provide data within the past 12 months"}]}`
- 4 SDK retries + 1 direct-HTTP reproduction, all 422, **0c billed** (validation precedes billing).
- `backtest:true` does NOT bypass the check (tested, 422).
- Boundary located empirically at zero cost: origin **2025-07** (last point 2025-07-01, 12 mo + 4 d old) → 422 rejected; origin **2025-08** → accepted. The rule is a strict rolling 12-month window on the last timestamp.
- Poison-probe methodology (deliberately invalid `filters`/`soft_horizon` fields to force free 422s) established that the validator short-circuits on one error at a time, so the recency status of a body cannot be probed without a submittable request — boundary testing used real submits of origins we wanted anyway.

**Consequence:** every battery origin ≤ 2025-06 (18 of the 21 spec origins; the task's 14-job plan over 2021-06..2025-06 in full) is unsubmittable. The 12-origin verdict floor from D4 **cannot be met**. Feasible fully-scorable set (6/6 targets realized, series ends 2026-05): {2025-08, 2025-09, 2025-10 (= pilot A, settled), 2025-11}. Date-shifting the series to evade the check was considered and REJECTED: it would misalign Sybilion's signal-retrieval/pretraining context with the pretended origin, turning the experiment into a different (and deceptive) test.

**Gates:** n/a — no forecast produced, no hypothesis tested, no BH row. Spend: **0c** (balance 8,311c unchanged).

**Wall-time:** ~15 min.

**Lesson → next action:** (1) The Sybilion API is a *live-forecasting* product — historical-origin backtesting via truncation is structurally blocked; any future skill audit must be **prospective** (submit at the real origin, wait for realization) or use the 4 feasible recent origins. (2) Baselines for the two new origins (2025-08/09) computed and committed (e23900a) BEFORE submission. (3) Battery proceeds at n=4 with an explicit UNDERPOWERED flag (Exp #3).

---

## Exp #4 — volatility (E2, sizing axis)          [status: FAIL vs EWMA — no conditional-vol model beats EWMA(0.94); GARCH(1,1)/GJR beat roll21 at h∈{5,21} (raw)]

*(Iteration-2b task, 2026-07-05. Pre-registered in `experiments.jsonl` ("E2/exp004", result PENDING) by the killed iteration-2 session BEFORE any run. Script `moonshot/experiments/exp004_vol.py` (written by that session, never executed) reviewed against the pre-registration; two gaps fixed BEFORE first execution: the promised G4 hyperparameter-step sensitivity block (HAR m-window 22→17/26, GARCH dist normal→t) was missing from the code, and a mid-run checkpoint write was added. One fix applied AFTER the first execution: EGARCH forecast determinism (lesson 1). Artifacts: `exp004_results.json`, `exp004_stdout.log`, addendum `exp004_dm_lag.py` → `exp004_dm_lag.json`/`.log`.)*

**Hypothesis:** Conditional-volatility models (HAR-RV, GARCH(1,1), EGARCH(1,1,1), GJR-GARCH(1,1,1)) beat naive vol filters (EWMA λ=0.94, rolling-21d historical variance) on QLIKE for daily EUA log-returns at h ∈ {1,5,21}d. Prior HIGH — "best-replicated skill in the EUA literature (5–20% loss reduction)" (RESEARCH_INPUTS §1/§4).

**Target:** T-vol (E2). Forward realized variance `RV_{t,h} = (1/h)·Σ_{i=1..h} r_{t+i}²` (average daily variance over the next h trading days; h=1 = squared next-day return). No intraday data exists in our stack, so daily r² is the RV proxy — unbiased but noisy; QLIKE (Patton 2011) is the proxy-robust primary metric, MSE-of-variance secondary/descriptive only.

**Data (provenance — REAL):** `data/moonshot/daily_drivers.parquet::eua_logret` — 2,847 daily log returns 2015-05-01..2026-05-29 (Infra D2; futures CSV cross-validated vs CO2.L, return-corr 0.961). 36 exact-zero returns in the full series; **0 of them land on an OOS target** (no folds dropped). Banned monthly JSON not touched.

**Models & protocol (baselines computed and printed FIRST on identical folds — iron rule 3):**
- Splits: `moonshot/eval.py::daily_splits` — expanding, min_train=1000, step=5, purge/embargo=h → **370/369/366 OOS folds** for h=1/5/21, origins 2019-03-21..2026-05-27; leakage asserts green per fold.
- Baselines: EWMA(λ=0.94) RiskMetrics recursion over full history ≤ origin; rolling-21d mean of r² — both flat across the h-step window (per-day variance forecasts of the average-daily-variance target).
- HAR-RV: OLS on (r²_d, rv_w5, rv_m22) at feature-origin s, label = h-day forward RV at s; training pairs restricted to s ≤ origin−h (`supervised_feature_end` embargo), refit every fold; forecasts floored at the 1st pctl of positive train labels (**floor never bound: 0 forecasts floored across all 1,105 folds**).
- GARCH family (`arch` 8.0.0): mean=Constant, dist=normal, returns ×100, rescale=False, refit at every origin (370 union origins); 21-step variance paths — analytic for GARCH/GJR, simulation (1,000 paths) for EGARCH; forecast of E[r²] = mean σ² over steps 1..h + μ̂². **0 non-convergences, 0 carried-forward fits** (normal AND t-dist passes).
- DM: one-sided (`alternative='less'`), NW-HAC truncation lag h−1 + HLN, as pre-registered.

**Metrics (QLIKE, primary; baseline levels h=1/5/21: EWMA 1.3857/0.3805/0.2749, roll21 1.4096/0.4171/0.3443):**

| Model | h | QLIKE | vs EWMA(0.94) ratio (p) | vs roll21 ratio (p) |
|---|---:|---:|---:|---:|
| HAR-RV | 1 | 1.4097 | 1.0173 (0.802) | 1.0001 (0.502) |
| GARCH(1,1) | 1 | 1.3748 | 0.9921 (0.265) | 0.9754 (0.0748) |
| EGARCH | 1 | 1.3843 | 0.9990 (0.476) | 0.9821 (0.182) |
| GJR | 1 | 1.3776 | 0.9941 (0.321) | 0.9773 (0.0918) |
| HAR-RV | 5 | 0.3892 | 1.0228 (0.591) | 0.9332 (0.229) |
| GARCH(1,1) | 5 | 0.3692 | 0.9703 (0.244) | **0.8852 (7.93e-3)** |
| EGARCH | 5 | 0.3786 | 0.9950 (0.466) | 0.9077 (0.0503) |
| GJR | 5 | 0.3701 | 0.9725 (0.259) | **0.8873 (8.11e-3)** |
| HAR-RV | 21 | 0.2584 | 0.9400 (0.400) | 0.7505 (0.139) |
| GARCH(1,1) | 21 | 0.2501 | 0.9099 (0.224) | **0.7264 (0.0246)** |
| EGARCH | 21 | 0.2592 | 0.9430 (0.368) | 0.7529 (0.0852) |
| GJR | 21 | 0.2514 | 0.9146 (0.235) | **0.7301 (0.0250)** |

**Headline: all 12 vs-EWMA pairs FAIL** (min p = 0.224, GARCH(1,1) h=21, ratio 0.910). Four vs-roll21 pairs pass raw p<0.05: GARCH(1,1) and GJR at h=5 (−11.5%/−11.3%) and h=21 (−27.4%/−27.0%). EGARCH-vs-roll21 h=5 misses at p=0.0503 (see lesson 1). HAR-RV — the literature favorite — is the WORST model on QLIKE at h≤5 and beats nothing anywhere.

**MSE-of-variance (secondary, descriptive only — no claims, no BH rows):** the ranking inverts — HAR wins MSE at h=1 (0.964 vs EWMA p=0.048; 0.889 vs roll21 p=0.0059) while losing QLIKE. Expected: OLS minimizes squared error, and MSE-of-variance is dominated by a few high-variance episodes while QLIKE punishes variance under-prediction. Exactly the pitfall-4 trap ("RMSE-only wins are how noise ships") — recorded, not claimed.

**DM truncation-lag power diagnostic (descriptive addendum, NOT new BH rows — `exp004_dm_lag.py`, replication guard vs landed JSON at 1e-9 PASSED):** the pre-registered lag h−1 is in FOLD units, but folds are 5 days apart, so actual target overlap is ceil(h/5)−1 folds (0 at h=5, 4 at h=21) — the registered test is over-conservative. At the tight lag: vs-EWMA verdicts UNCHANGED (g11 h=21 p 0.224→0.224 — the failure is genuine noise-limited power at n=366, not a HAC artifact); vs-roll21 passes strengthen (g11 h5 7.93e-3→4.30e-3, gjr h5 8.11e-3→4.60e-3, g11 h21 0.0246→0.0190, gjr h21 0.0250→0.0198; egarch h5 0.0503→0.0340 — would pass at the tight lag, but the registered value stands).

**G1 ✓** — leakage asserts green on every fold; splits self-validate (eval.py); 0 NaN/degenerate forecasts; 0 GARCH non-convergences; HAR floor never bound. Shuffled-target HAR (every 10th fold): h=1 shuffled 1.728 vs real 1.604 — conditional info helps slightly; h=5 shuffled 0.673 vs real 0.768; h=21 0.407 vs 0.417. Interpretation: label-shuffling an intercept-dominated regression collapses to "predict the expanding mean of past RV" — itself a legitimate decision-time forecast, so nonzero shuffled performance is NOT a leak signature (a leak would inflate REAL skill; real HAR failed everywhere). That the unconditional expanding level BEATS real HAR at h=5 and ties at h=21 is itself informative: most of the h≥5 QLIKE game is getting the variance LEVEL right, not the dynamics.

**G4 (for the four raw passes) ✓** — halves both positive: g11-vs-r21 h5 +16.9%/+0.3%, gjr h5 +16.4%/+0.6% (FLAG: H2 barely positive — the h5 edge is H1-concentrated, 2019–22 COVID/energy-crisis era); g11 h21 +33.5%/+10.0%, gjr h21 +32.9%/+10.2% (healthier). 8-chunk win rates 5/8, 5/8, 6/8, 6/8 ≥ 55%. Hyperparameter step: dist normal→t leaves all four ratios essentially unchanged (0.887/0.890/0.720/0.725 — no sign flip); HAR m-window 17/26 flips nothing either; the ONLY sign flip in the whole sensitivity grid is egarch(t)-vs-EWMA h=1, a ratio≈0.999 pair — irrelevant. G2 effect-size screen (≥2%, ratio<0.98): vs EWMA only g11/gjr h5 (~3%) and all models h21 (6–9%) clear it — none significant; vs roll21 all four raw passes clear it comfortably.

**Gates summary:** G1 ✓ · G2 vs the binding baseline (EWMA) FAIL at every horizon (effect present at h=21 but ≤9%) · G3: 24 pre-registered raw p's in the ledger (E2a–E2x); 4 raw passes, all vs roll21; provisional BH q=0.10 at current family m=35 (machine-checked via `eval.benjamini_hochberg`): **all four — E2l, E2p, E2t, E2x — survive** (joint rejected set: E1a/E1f/E1g/E6a/E6b + these four); E2n and every vs-EWMA row fall. The h=21 rows are borderline (p≈0.025 vs threshold ≈0.026) and can drop if tonight's family grows — final pass end-of-night · G4 ✓ for the four raw passes (with the H1-concentration flag at h5) · **G5 NOT EARNED — the pre-condition "beats EWMA at p<0.05" failed; no vol→CVaR-sizing hook for iteration 3.**

**Skeptic verdict:** The literature prior (5–20% loss reduction, "best-replicated skill") did NOT reproduce against the baseline that matters. EWMA(0.94) is a fixed-parameter IGARCH — the estimated GARCH family recovers mean-reversion that a flat 21-day window lacks (hence the large, real wins over roll21 at h=21) but adds at most 9% QLIKE over RiskMetrics, indistinguishable from zero at n≈370 folds. The literature results lean on (a) intraday realized variance — our daily-r² proxy both weakens HAR's regressors and adds proxy noise to every loss — and (b) frequently, MSE-family metrics where HAR "wins" here too (descriptively). The roll21 victories are wins over a straw man; the honest deliverable is: **use EWMA(0.94) (or GARCH(1,1), statistically indistinguishable) as the vol input for CVaR sizing, and stop spending nights on this axis.** Kill criterion "3 variants failing G2 ⇒ abandon target" applies to the vs-EWMA family: 4 model families failed at all 3 horizons.

**Wall-time:** ~50 min (review+fix ~15 min; run 1 117 s; determinism investigation + pinned rerun 186 s; lag addendum ~100 s; entry+ledger ~15 min).

**Lesson → next action:**
1. **`arch` reproducibility trap:** `forecast(method='simulation', random_state=...)` silently IGNORES `random_state` — simulation shocks come from the distribution object's own entropy-seeded generator. Fix: attach `Normal(seed=...)`/`StudentsT(seed=...)` to `model.distribution` before fitting (verified bit-identical across processes). This mattered: the non-deterministic first run put egarch-vs-roll21 h=5 at p=0.0438 (<0.05), the pinned rerun at p=0.0503 (>0.05) — simulation noise alone flipped a verdict at the 0.05 boundary. Registered value = deterministic run: FAIL.
2. EWMA(0.94) is the champion practical vol filter for this stack; roll21 is dominated and should never be used for sizing. GARCH(1,1)'s h=21 edge over EWMA (−9%, p=0.22) is a power problem, not evidence of absence — but with effect ≤9% and EWMA free, it is not worth iteration-3 compute. If it ever matters: step=1 folds (~1,846 origins) with overlap-aware HAC is the design, per the lag addendum.
3. For E3 (bands): the shuffled-target finding — unconditional variance LEVEL beats conditional dynamics at h≥5 on QLIKE — suggests calibrated-width bands need a good slow level estimate more than GARCH dynamics. Feed EWMA/expanding-level variance into the band baseline first.
4. End-of-night BH: E2a–E2x raw p's are all in the ledger. Provisional machine-checked joint BH at m=35 rejects {E1a, E1f, E1g, E2l, E2p, E2t, E2x, E6a, E6b}; E6d (0.0416) and E2n (0.0503) fall. Procedural warning from this task: BH step-up must scan ALL ranks for the largest i with p_(i) ≤ i·q/m — a hand-scan that stops at the first failing rank wrongly drops E2t/E2x/E6b (E6b at rank 9 rescues ranks 7–8). Use `eval.benjamini_hochberg`, never scan by hand.


---

## Exp #5 — classical-floor (E4, mandatory floor for E3)          [status: DONE — ALL 21 legs FAIL vs naive bands; floor = RW-drift-log / AutoETS]

*(Iteration-2b task, 2026-07-05. Pre-registered in `experiments.jsonl` ("E4/exp005", 21 rows) before the run; script `moonshot/experiments/exp005_classical_floor.py` was written by the killed iteration-2 session and reviewed against spec + eval.py before reuse; the daily statsforecast leg had been killed at ~150/370 origins with no results file — rerun from scratch this session (results land atomically at leg end, so no partial contamination). Artifacts: `exp005_baselines_{daily,dailyx,monthly}.json`, `exp005_results_{daily,dailyx,monthly,shuffledx}.json`, `exp005_summary.json`, `exp005_stdout.log`.)*

**Hypothesis:** Classical probabilistic models (statsforecast 2.0.3 AutoARIMA / AutoETS / AutoTheta on price levels, 19 quantiles p05–p95 from prediction intervals) beat naive band baselines (RW-drift Gaussian bands in log space, PRIMARY) on CRPS for daily EUA settle at h∈{1,5,21}d and monthly close at h∈{1,3,6}m (confirmatory); ARIMAX with lagged drivers beats plain AutoARIMA. **Purpose: establish the classical FLOOR that E3 foundation models must beat (MANDATORY per RESEARCH_INPUTS #E4 before crediting any foundation model).**

**Target:** T-bands floor (E4). Daily levels h∈{1,5,21}; monthly h∈{1,3,6} confirmatory. Documented deviation: spec table says "daily returns"; run on daily LEVELS so CRPS is directly comparable to E3 band forecasts (AutoARIMA differences internally via unit-root tests).

**Data (provenance — ALL REAL):** `data/moonshot/daily_drivers.parquet::eua_settle` (Infra D2, real futures CSV, 2,848 trading days 2015-04-30..2026-05-29); X-variant on the contiguous subsample 2017-11-21..2026-01-30 (n=2,104) where 21-trading-day-lagged log gas/coal/Brent all exist (lag ≥ max horizon ⇒ every X row known at origin for all steps to h=21 — no future covariates); `eu_ets_monthly_prices.json` (repo root, 134 real monthly closes, validated Exp #0 — NOT the banned `data/raw/eua_prices_monthly.json`).

**Protocol:** `moonshot/eval.py` `daily_splits` (expanding, min_train=1000, step=5 → 370/369/366 folds at h=1/5/21) and `monthly_splits` (min_train=60, step=1 → 74/72/69 folds); fit once per origin, forecast h_max, score each valid h; baselines computed on identical folds BEFORE any model (iron rule 3); CRPS (19-τ quantile approx) primary; pinball p10/50/90, MASE, 80/90 coverage secondary; DM one-sided (model < baseline) NW-HAC+HLN on pointwise CRPS with dependence horizon in FOLD units = ceil(h/step); quantile rows sorted (monotone enforcement).

**Metrics (daily; mean CRPS, DM p one-sided vs rw_drift_log):**

| Model | h=1 CRPS (p) | h=5 CRPS (p) | h=21 CRPS (p) | cov80 (h=1/5/21) |
|---|---|---|---|---|
| rw_drift_log (baseline) | **0.8703** | 1.8929 | 3.7093 | 0.857/0.883/0.904 |
| rw_drift_arith | 0.8906 | 1.9241 | 3.6474 | 0.614/0.642/0.639 |
| seasonal_naive m=5 | 2.1032 | 2.0374 | 4.5312 | 0.503/0.518/0.254 |
| auto_arima | 0.9035 (0.970) | 1.9467 (0.947) | 3.6696 (0.346) | 0.611/0.650/0.615 |
| auto_ets | 0.8710 (0.579) | **1.8798** (0.135) | **3.6201** (0.0891) | 0.862/0.862/0.883 |
| auto_theta | 0.8925 (0.967) | 1.9516 (0.967) | 3.6749 (0.379) | 0.638/0.623/0.645 |
| arima_x vs arima_plain (subsample, ratio/p) | 1.0133 (0.902) | 1.0023 (0.592) | 0.9927 (0.364) | — |

Monthly (confirmatory, n=74/72/69): every model/h FAILS vs rw_drift_log (best raw: auto_theta h=6 ratio 0.8662, p=0.159; auto_ets h=6 0.9020, p=0.226). Full table in `exp005_summary.json`; ledger rows E4m–E4u.

**THE FLOOR (what E3 must beat, per `exp005_summary.json::floor`):** daily h=1 **rw_drift_log 0.8703**; h=5 **auto_ets 1.8798**; h=21 **auto_ets 3.6201**. Monthly h=1 auto_ets 3.7648; h=3 auto_theta 6.2956; h=6 auto_theta 8.7024.

**Gates:**
- **G1 ✓** — 0 model-fit errors across all legs; shuffled-X control (time-permuted X, seed 42, every 10th origin): arima_x_shuffled vs arima_plain CRPS ratios 1.005/0.979/1.055 at h=1/5/21 — no skill from permuted covariates, no leak signature; splits self-validate (eval.py leakage guards).
- **G2 ✗ for every classical leg** — no model reaches ratio < 0.98 with significance on ≥100 folds; best daily effect auto_ets h=21 −2.4% (p=0.0891), best monthly −13.4% (p=0.159, n=69).
- **G3 ✗** — all 21 raw p ≥ 0.089; nothing to correct.
- **G4** — n/a (no G2 pass); for the record auto_ets h=21 halves = (1.002, 0.954) — H1 side is negative-skill, would have failed the halves criterion anyway.
- **G5** — n/a.

**Skeptic verdict:** Confirms the mission brief's hard context on a new axis: EUA daily/monthly price LEVELS are ≈ RW even in distribution — auto-selected ARIMA/ETS/Theta cannot out-forecast a drift-adjusted Gaussian band on CRPS at any tested horizon, and lagged energy drivers add nothing (E4j–l, consistent with E1's feature-model failures). AutoETS essentially REPRODUCES the random walk (ratio 1.0009 at h=1) rather than beating it; its h=21 "edge" (−2.4%, p=0.089) is small, insignificant, and H1-negative. Coverage: rw_drift_log and auto_ets are the only well-calibrated band producers (cov80 0.86–0.90); ARIMA/Theta default intervals are badly too narrow (cov80 0.61–0.65) — a warning for any downstream user of statsforecast default intervals on this series. The floor is LOW (a naive band), which is exactly why it is mandatory: any E3 model that cannot beat it has no claim.

**Wall-time:** baselines 9 s + monthly 13 s + daily 315 s + dailyx 393 s + shuffledx 39 s ≈ 13 min compute (7 workers); incl. review + rerun + entry ≈ 35 min.

**Lesson → next action:**
1. The E3 unlock bar is now numeric: beat 0.8703 / 1.8798 / 3.6201 CRPS on the same folds with DM p<0.05 (floor holders rw_drift_log / auto_ets / auto_ets).
2. statsforecast default prediction intervals are miscalibrated on EUA (except ETS) — never ship them raw; conformal wrapping is the honest fix (tested in Exp #6).
3. Covariate levels lagged 21d carry no incremental band information (E4j–l) — consistent with the literature's "covariates matter at business-cycle frequency, not daily bands".


---

## Exp #6 — bands-chronos (E3, the Sybilion-replacement axis)          [status: FAIL vs floor — Chronos-2 ties the random walk; covariates add nothing; conformal RW sub-min-effect. E5 STAYS LOCKED]

*(Iteration-2b task, 2026-07-05. Pre-registered in `experiments.jsonl` ("E3/exp006", 12 rows E3a–E3l + unlock rule + coverage gate) BEFORE the run; script `moonshot/experiments/exp006_bands_chronos.py` → `exp006_results_daily.json`, `exp006_results_dailyx.json`, `exp006_summary.json`, `exp006_stdout.log`. All scoring/DM/splits imported from exp005/eval.py — identical folds and conventions as the Exp #5 floor.)*

**Hypothesis:** Chronos-2 zero-shot probabilistic forecasts (19 quantiles p05–p95) and/or split-conformal RW bands beat the Exp #5 classical floor on CRPS for daily EUA settle at h∈{1,5,21}; past-only covariates (gas/coal/Brent/power) improve Chronos-2 over its own zero-shot.

**Target:** T-bands (E3 in RESEARCH_INPUTS §1) — calibrated p05–p95 bands, h=1–21d. Prior MED-HIGH ("calibration achievable without point skill; covariates are the proven lever").

**Data (provenance — ALL REAL):** `data/moonshot/daily_drivers.parquet::eua_settle` (Infra D2, 2,848 trading days); covariate leg on the contiguous window 2017-10-23..2025-12-31 (n=2,104) where all 4 raw covariates are non-NaN. Covariates passed PAST-ONLY (EOD closes known at origin EOD; no future values ever passed — leakage-free by construction, verified in-script by context-ends-at-origin asserts per fold).

**Model + config:** `amazon/chronos-2` via chronos-forecasting 2.3.1 (`Chronos2Pipeline.predict_quantiles`, CPU, batch 32, full context). The spec's chronos-bolt-small CPU fallback was NOT needed — Chronos-2 runs at ~0.3–1.2 s/series on CPU (daily leg 113 s, covariate leg 270 s). Variant (c): split-conformal RW bands — e_i = log y[i+h] − log y[i] for all i+h ≤ origin (train residuals only), two-sided (n+1)-adjusted order statistics, band = y_origin·exp(Q_τ(e)). Quantile crossings in raw Chronos output: 316/370 batched forecasts had ≥1 crossing pre-sort → rows sorted (same enforcement as exp005; logged in meta).

**Protocol:** identical to Exp #5 — `moonshot/eval.py` daily_splits (expanding, min_train=1000, step=5 → 370/369/366 folds), CRPS (19-τ) primary, DM one-sided NW-HAC+HLN with fold-unit horizon ceil(h/5); comparator pointwise CRPS aligned on common origins from the landed exp005 artifacts; subsample leg computed its own rw_drift_log baseline on identical folds BEFORE the models.

**Metrics (daily, mean CRPS; p = one-sided DM-HLN vs stated comparator):**

| Leg | h=1 | h=5 | h=21 |
|---|---|---|---|
| floor (exp005): rw_drift_log / auto_ets / auto_ets | 0.8703 | 1.8798 | 3.6201 |
| **chronos2_zs** | 0.8881 (vs rw: 1.0204, p=0.811) | 1.8903 (vs rw: 0.9986, p=0.470; vs ets: 1.0056, p=0.640) | 3.6170 (vs rw: 0.9751, p=0.204; vs ets: 0.9991, p=0.483) |
| **conformal_rw** | 0.8622 (0.9907, p=7.1e-3) | 1.8739 (0.9900, p=2.9e-3) | 3.6683 (0.9889, p=0.061) |
| chronos2_cov vs own zs (subsample, 221/220/217 folds) | 1.1470 vs 1.0952 (1.0474, p=0.965) | 2.4436 vs 2.4515 (0.9968, p=0.407) | 4.4290 vs 4.4725 (0.9903, p=0.260) |

**Coverage gate (task spec: cov80 ∈ [0.72,0.88], cov90 ∈ [0.85,0.95]):** chronos2_zs cov80 = 0.800/0.751/0.779 (all IN), cov90 = 0.886/**0.846 (OUT, −0.4pp)**/0.888; conformal_rw cov80 = 0.814/0.837/0.874 (all IN), cov90 = 0.922/**0.951 (OUT, +0.1pp)**/0.948; chronos2_cov all IN (cov80 0.756–0.811, cov90 0.864–0.903). Both violations are marginal single-cell misses at h=5; every other cell of every variant is in-band — calibration is broadly achievable, exactly as the prior said. For reference the Gaussian rw_drift_log sits at cov80 0.857–0.904 (h=21 slightly over-wide).

**Gates:**
- **G1 ✓** — context-ends-at-origin asserted every fold; 0 NaN forecasts; crossings sorted+logged; shuffled-covariate control (time-permuted covariates, seed 42, every 10th subsample origin): cov-vs-zs ratios 0.991/0.979/1.018 — statistically indistinguishable from the real covariates' 1.047/0.997/0.990, i.e. the covariate channel carries no signal rather than a leak. **Epistemic caveat (pre-registered): Chronos-2 (released 2025-11) may have EUA-correlated series in its pretraining corpus covering most OOS folds (2019-04..2026-04) — any PASS would only be an upper bound on live skill. It FAILED even with that potential advantage, which makes the FAIL extra-conclusive.**
- **G2** — chronos2_zs: FAIL at h=1/5 (ratio ≥ 0.999); at h=21 the −2.5% vs rw_drift_log clears the effect floor but not significance. conformal_rw: raw-significant at h=1/5 (p=7.1e-3/2.9e-3) **but effect −0.9%/−1.0% < the pre-registered 2% minimum ⇒ G2 FAIL by the noise-mining guard** — reported, not claimed. chronos2_cov: FAIL (h=1 actively worse).
- **G3 ✗** — no leg passes G2+G3 jointly; E3g/E3h p-values enter the BH family but the claims are withheld on effect size regardless of BH outcome.
- **G4 (descriptive)** — conformal edge is at least stable in sign: halves (1.001,0.982)/(0.998,0.984)/(0.996,0.983), 8-chunk win 6/8, 6/8, 4/8 at h=1/5/21; chronos h=21 halves 1.004/0.951 — H2-only. Sensitivity ctx512 (every 10th origin, aligned folds): h=1 ratio 0.89 (better!), h=5 1.02, h=21 1.12 (much worse) — full context is the right default; the mixed sign kills any short-context salvage story.
- **G5** — n/a (nothing to ship).

**E5-unlock decision (pre-registered rule):** a Chronos variant had to beat the floor holder (h=1 rw_drift_log, h=5/21 auto_ets) at p<0.05 on ≥1 horizon. Best Chronos result anywhere: h=21 vs rw_drift_log ratio 0.9751 at p=0.204; vs the actual floor holder 0.9991 at p=0.483. **Unlock = FALSE → E5 fine-tune stays locked** (`exp006_summary.json::unlock_e5`).

**Skeptic verdict:** The headline claim of the E3 program — "a foundation model gives you calibrated bands worth crediting" — is dead on this series: Chronos-2 zero-shot reproduces the random walk's CRPS almost exactly (±2.5%, never significant), its covariate channel is inert-to-harmful (matching E4's ARIMAX and E1's feature models — third independent confirmation that daily energy-driver levels carry no incremental EUA signal), and the only statistically significant novelty (conformal beats Gaussian bands by ~1%) is below the pre-registered effect floor and rests on band SHAPE, not information. What survives for production is unglamorous and useful: (i) RW + drift bands are the honest default; (ii) if slightly sharper tails are wanted, the split-conformal wrap is free, train-only, and never worse; (iii) calibration gates pass almost everywhere, so the CVaR optimizer can be fed honestly WITHOUT Sybilion — which was the actual mission question. The Sybilion battery's own CRPS-ratio benchmark (1.024 vs best naive on the pilot origin) now has a fully classical in-house reference frame: nobody in this comparison set — commercial API, foundation model, or classical stats — beats naive bands on this series.

**Wall-time:** compute daily 113 s + dailyx 270 s + report <5 s ≈ 7 min; incl. model download, API introspection, script, entries ≈ 50 min.

**Lesson → next action:**
1. E3/E4/E5 family is CLOSED for price bands: 33 registered legs (21+12), zero G2+G3 joint passes. Per the family kill rule, abandon the "beat naive bands" target; keep rw_drift_log (or its conformal wrap) as the production band generator.
2. The conformal wrap is the one keeper: identical point behaviour, empirically calibrated tails from train residuals only, ~1% CRPS bonus — wire it into the band feed for the CVaR optimizer as a no-risk default.
3. Do NOT run E5 fine-tuning (locked by pre-registered rule). Any future foundation-model effort on this series must target a different axis (vol interaction, auction microstructure) — not level bands.
4. End-of-night: E3a–E3l raw p's are in the ledger for the BH q=0.10 pass across the whole family.

---

## Skeptic V-iter2 — adversarial replication of Exp #4/#5/#6/#7 + Sybilion pilot + full-family BH          [status: DONE — all headline numbers CONFIRMED; two G-status CORRECTIONS]

*(Iteration-2b skeptic task, 2026-07-05. Fresh code path: `moonshot/experiments/skeptic_iter2.py` → `skeptic_iter2.json` + per-leg logs `skeptic_iter2_{e2,e4,e3,e6,syb,bh}.log`. Splits, targets, baselines, CRPS/QLIKE/Brier scoring, alignment and DM (NW-HAC Bartlett + HLN, t(T−1)) all re-implemented from scratch — no imports from `moonshot/eval.py` or the experiment scripts on the verification paths; model refits necessarily go through the same libraries (that IS the model definition). Where full refits were run (GARCH, AutoETS subset, Chronos subset, conformal, BSADF walk-forward), they replicate the landed artifacts to rounding.)*

**(a) E2 / Exp #4 (vol) — CONFIRMED, incl. the negative headline.** Independent rebuild of splits (370/369/366 folds), forward-RV targets, EWMA/roll21 baselines, HAR (fresh lstsq implementation) and full GARCH(1,1)/GJR refits at all 370 origins: **all 18 replicated pairs match the landed ratios and p-values to 4 decimals** (e.g. g11-vs-ewma h21 0.9099/p=0.2244; g11-vs-roll21 h5 0.8852/p=7.93e-3, h21 0.7264/p=0.0246). "0 zero-proxy folds dropped" and "0 non-convergences" confirmed. Leakage probes: target = r2[origin+1..origin+h] only (max|diff| 5e-17 vs manual); EWMA at origin from truncated series identical (0.0) — no RV-window/feature overlap. EGARCH pairs not refit (simulation leg; all registered FAILs stand); the seeded-distribution determinism mechanism verified independently (2 seeded fits bit-identical, 0.0). **The "FAIL vs EWMA" headline is genuine, not a scoring artifact.**

**(b) E4 / Exp #5 (classical floor) — CONFIRMED, all 21 rows.** rw_drift_log baseline recomputed from scratch on every fold: pointwise max|diff| 5e-9 (= the artifact's 8-dp rounding) at all three horizons; floor numbers 0.8703/1.8798/3.6201 exact. AutoETS re-fit on every 5th origin (74 origins × 3 h): pointwise-exact. All 21 DM rows (E4a–E4u incl. ARIMAX and monthly legs) re-derived from landed pointwise CRPS with the hand-rolled DM: **every ratio and p matches** (E4f 0.9760/p=0.08908; E4j–l 0.9022/0.5924/0.3643; E4u 0.8662/p=0.1591).

**(c) E3 / Exp #6 (bands) — CONFIRMED, all 12 rows; leakage hunts negative.** Split-conformal RW bands fully recomputed with a fresh implementation that structurally enforces calibration residuals i+h ≤ origin: pointwise-exact vs the landed artifact (5e-9) ⇒ **the landed conformal calibration never touched test data**. Chronos-2 zero-shot re-run on every 10th origin with contexts hard-clipped at the origin: pointwise CRPS max|diff| ≤ 1.2e-5 (float32 batching noise) ⇒ **the landed contexts did not cross origins** (any leakage would produce macroscopic diffs). All 12 DM rows match (E3g 0.9907/p=7.05e-3, E3h 0.9900/p=2.87e-3, rest FAIL as landed); coverage cells and the marginal h=5 cov90 misses (0.846 / 0.951) confirmed; **E5 unlock = FALSE re-derived independently.** E3g/E3h survive full-family BH (below) but remain correctly UNCLAIMED under the pre-registered 2% G2 effect floor.

**(d) E6 / Exp #7 (regime) — CONFIRMED as registered; interpretation CORRECTED (base-rate confound).**
- Kernel: endpoint BSADF verified against an EXTERNAL reference for the first time — sup over all admissible starts of `statsmodels adfuller(maxlag=0, regression='c')` on 4 random 504-day windows: max|diff| = 1.4e-14 (the landed run had only cross-checked against carbonedge's own kernel).
- No label look-ahead: flags recomputed from truncated series identical (0.0); Y_t uses flags in (t, t+21] only; a completely fresh walk-forward (own splits, own embargo, own Laplace conditionals) reproduces the landed pointwise dump exactly (0 y-mismatches, pred diffs = 6-dp rounding) and all four tests: E6a 0.8142/p=2.45e-3, E6b 0.8458/p=0.0255, E6c 1.0387/p=0.855, E6d 0.9240/p=0.0416.
- **CORRECTION (skeptic sensitivity, no new BH rows):** a PSY-free rolling-504d base rate scores Brier 0.1021 vs expanding 0.1145 (ratio 0.892, p=0.092) — pure recency captures roughly half the claimed skill. m1 vs this rolling base: ratio 0.913, **p=0.14 — not significant**; on the 262 unflagged OOS origins the rolling base rate is marginally BETTER than m1 (0.09399 vs 0.09424); m1's entire edge over recency sits in the 3 flagged origins (episode persistence). E6a stands as registered (the pre-registered comparator was the expanding base rate), but the claim to ship is "recency-corrected base rate + episode persistence", NOT "PSY flag carries incremental predictive signal" — the latter is unproven at n(flagged)=3. This sharpens Exp #7's own skeptic verdict into a quantified negative.

**(e) Sybilion battery — pilot A CONFIRMED; process CONFIRMED; batch 2 settled, unscored.** Actuals alignment: realized targets 2025-11..2026-04 match `eu_ets_monthly_prices.json` exactly; train_len 127 correct. Sybilion CRPS recomputed from the stored quantile grid with fresh code: 4.6320, pointwise diff 0.0; seasonal-naive-m12 baseline recomputed from scratch: pointwise diff 0.0; ratio 1.0241 exact. Commit-before-submission verified from git metadata vs the spend log: d5c040a (baselines) 01:00:31Z < first submit 01:01:34Z; e23900a (2025-08/09 baselines) 08:18:23Z < batch-2 submits 08:20:45Z+. Live probe (free GETs): the 3 batch-2 jobs (2025-08/09/11) settled server-side at 393/387/392c; balance **7,138c** ≥ the 3,000c hard floor; artifacts not yet harvested/scored — the battery verdict (Exp #3) remains open and owned by the battery task. This skeptic task spent **0c**.

**(f) Full-family Benjamini-Hochberg (q=0.10) — the ledger-wide G3 pass, machine-checked via `eval.benjamini_hochberg` AND an independent step-up reimplementation (identical rejections):**

| Family m=68 (E1a–g, E2a–x, E3a–l, E4a–u, E6a–d) | Result |
|---|---|
| **SURVIVE** | **E1a (5.73e-5), E1f (6.66e-3), E1g (4.55e-5), E2l (7.93e-3), E2p (8.11e-3), E3g (7.05e-3), E3h (2.87e-3), E6a (2.45e-3)** |
| DROP vs the provisional m=35 set | **E2t (0.0246), E2x (0.0250), E6b (0.0255)** — the h=21 GARCH/GJR-vs-roll21 rows and the dominated E6b row lose G3 at the full family |
| Also fall | E6d (0.0416), E2n (0.0503), E3i (0.061), all other rows |
| Sensitivity | survivor set UNCHANGED at m=70 (two non-significant battery rows added); if the battery verdict later registers p-values < ~0.025 the boundary rows could re-enter — re-run BH once E-SYB lands |

Note E3g/E3h survive BH but are excluded from claims by the pre-registered 2% effect floor (G2), and E2l/E2p pass G3 but their G2-binding baseline (EWMA) comparison FAILED — none of tonight's E2/E3 survivors upgrade to shippable claims; the BH pass changes G-status bookkeeping, not deliverables.

**Verdicts per headline claim:**

| Claim | Verdict |
|---|---|
| E2: no vol model beats EWMA(0.94) (min p=0.224); GARCH/GJR beat roll21 raw at h5/h21 | **CONFIRMED** (independent refit exact; leakage probes clean) |
| E2: E2l/E2p/E2t/E2x survive BH | **CORRECTED** — E2l/E2p survive; **E2t/E2x drop at m=68** (provisional m=35 survival overturned, exactly as flagged) |
| E4: all 21 classical legs FAIL vs naive bands; floor 0.8703/1.8798/3.6201 | **CONFIRMED** (fresh baseline recompute pointwise-exact; all DM rows match) |
| E3: Chronos-2 ties RW, covariates inert, conformal ~1% sub-floor; E5 stays locked | **CONFIRMED** (no context crossing, no calibration-test contact; unlock FALSE re-derived) |
| E6a: PSY monitor beats expanding base rate (−18.6%, p=2.45e-3) | **CONFIRMED as registered; interpretation CORRECTED** — not significant vs a recency-only rolling base rate (p=0.14); survives BH m=68 |
| E6b marginal pass; E6c FOCuS FAIL; E6d marginal | **CONFIRMED numerically; E6b and E6d fall at full-family BH** |
| Sybilion pilot A ratio 1.024 vs best naive; baselines pre-committed | **CONFIRMED** (0-diff recompute; git timestamps verified) |

**Wall-time:** ~50 min (E2 refits 25 s + all other legs < 3 min compute; entry/ledger ~20 min).

**Lesson → next action:**
1. The night's evaluation stack is trustworthy end-to-end: five independent re-implementations (splits, metrics, DM, BH, walk-forwards) reproduced every landed number to rounding — future skeptic passes can focus on interpretation confounds, not arithmetic.
2. The E6 G5 hook design should gate on the CORRECTED model: rolling/recency base rate as the default band-width modulator, PSY flag only as an episode-persistence RED latch — do not present the overlay as bubble-flag alpha.
3. Re-run `leg_bh` of `skeptic_iter2.py` after the Sybilion battery verdict registers its rows — the m=68 survivor set is otherwise final for tonight.

---

=== ITERATION 2 SUMMARY ===          (written 2026-07-05, branch `prediction-moonshot`; iteration 2 was killed mid-flight by a session limit and finished as iteration 2b; every headline below was adversarially replicated by Skeptic V-E1 / Skeptic V-iter2 with fresh code)

## What ran / final status (skeptic-corrected)

| Item | Status | Gates | One-line result (incl. skeptic corrections) |
|---|---|---|---|
| E1 / Exp #2 — auction discount (WHERE) | **PASS (champion roll20)** | G1 ✓ G2 ✓ G3 ✓ (BH m=68) G4 ✓ G5-lite marginal | roll20 MAE 1.3244 vs zero 1.4384 (−7.9%, p=5.73e-5, 837 OOS folds); ALL feature models (ridge/LGBM/QuantReg) fail; event-prob leg E1f passes (Brier −7.2%, p=6.66e-3). **Skeptic V-E1:** E1a CONFIRMED exactly, but edge is EPISODIC (2023 and 2024 individually ≈0%); E1g CORRECTED — +0.105 EUR/t vs always-secondary dies at fee 0.20 or +50 bp carry stress; **only the edge vs ALWAYS-AUCTION is assumption-robust (p≤1e-15 in all 18 scenarios)** → ship as auction-AVOIDANCE overlay, not alpha vs secondary. |
| E2 / Exp #4 — volatility (sizing axis) | **FAIL vs EWMA** | G1 ✓ G2 ✗ (binding baseline) G5 NOT earned | No conditional-vol model beats EWMA(0.94) at any h (12 pairs, min p=0.224); GARCH(1,1)/GJR beat roll21 at h=5 (E2l/E2p, −11.5%/−11.3%, survive BH m=68) — but roll21 is a straw man. h=21 rows E2t/E2x DROP at full-family BH (skeptic; the flagged borderline materialized). HAR-RV worst at h≤5. **Deliverable: EWMA(0.94) as the CVaR vol input; axis closed.** Skeptic: all 18 replicated pairs exact; leakage probes clean. |
| E4 / Exp #5 — classical floor | **DONE — all 21 legs FAIL vs naive bands** | G1 ✓ G2 ✗ G3 ✗ | Floor E3 had to beat: h=1 rw_drift_log **0.8703** / h=5 auto_ets **1.8798** / h=21 auto_ets **3.6201** CRPS; ARIMAX covariates add nothing; statsforecast default intervals miscalibrated except ETS. Skeptic: all 21 rows re-derived exact (rw_drift_log recompute pointwise 5e-9). |
| E3 / Exp #6 — bands/Chronos-2 (Sybilion-replacement axis) | **FAIL vs floor — E5 STAYS LOCKED** | G1 ✓ G2 ✗ (conformal < 2% floor) G3 ✗ joint | Chronos-2 zero-shot ties the RW (±2.5%, p≥0.20); past-only covariates inert-to-harmful (3rd independent confirmation drivers carry no daily EUA signal); split-conformal RW bands −0.9%/−1.0% at h=1/5 significant raw (E3g/E3h survive BH) **but below the pre-registered 2% effect floor ⇒ reported, not claimed**; coverage gates broadly pass → calibrated bands WITHOUT Sybilion are the production answer (rw_drift_log + free conformal wrap). Skeptic: conformal calibration verifiably train-only; contexts origin-clipped; unlock=FALSE re-derived. |
| E6 / Exp #7 — regime overlay (WHEN) | **PASS E6a** | G1 ✓ G2 ✓ G3 ✓ (BH m=68) G4 ✓ G5 design-only | PSY monitor Brier 0.0932 vs expanding base 0.1145 (−18.6%, p=2.45e-3, 265 folds); FOCuS adds nothing (E6c FAIL, 1 trigger/11y); E6b/E6d fall at full-family BH. **Skeptic CORRECTION:** a PSY-free rolling-504d base rate captures ~half the skill (ratio 0.892); m1 vs rolling base p=0.14 n.s.; incremental PSY signal beyond recency UNPROVEN (flagged n=3, episode persistence only) → ship recency base rate as default modulator + PSY flag as RED persistence latch. |
| Sybilion pilot B / Exp #3a | **KILLED — API-infeasible, 0c** | n/a | API rejects any series whose last point is >12 months old (422; boundary 2025-07 rejected / 2025-08 accepted; backtest:true no bypass) ⇒ all 18 pre-2025-07 battery origins unsubmittable; 12-origin verdict floor unreachable. |
| Sybilion battery / E-SYB Exp #3 | **OPEN — settled server-side, unharvested** | G2 underpowered by design (n=4) | Pilot A scored: CRPS ratio **1.024 vs best naive (seasonal-m12)** — does not beat naive bands on that origin. Batch-2 jobs (origins 2025-08/09/11) settled at 393/387/392c; artifacts NOT yet harvested/scored — **battery verdict owed to iteration 3 (harvest = free GETs); UNDERPOWERED flag mandatory; PASS would be upper bound only (recency contamination), FAIL conclusive.** |
| Skeptic V-iter2 | DONE | — | Every headline number from E2/E4/E3/E6/Sybilion replicated with fresh code (zero eval.py imports on verification paths); two substantive corrections: full-family BH drops E2t/E2x/E6b(+E6d), and the E6a recency confound (both folded in above). |

**Iteration-2 net:** four claims are fully gated and skeptic-survived (E1a, E1f, E1g-as-avoidance, E6a-as-recency+persistence); three whole model families (conditional vol vs EWMA, classical bands, foundation-model bands) are honestly CLOSED as no-skill vs their binding baselines — which is itself the mission answer: **naive-plus-calibration is the production stack; nobody in the comparison set (commercial API, foundation model, classical stats) beats naive bands on this series.**

## Spend status (live `GET https://api.sybilion.dev/api/v1/me`, this task, 0c spent)

- Balance **7,138c (EUR 71.38)**, tier 2, tranche expires 2026-09-13. Headroom above the 3,000c HARD floor: **4,138c**.
- Iteration-2 total spend: **1,585c** by balance delta (8,723 → 7,138): pilot A 411c + batch-2 settles 393+387+392 = 1,172c + 2c metering rounding. Exp #3a and both skeptic tasks spent 0c.

## Interim full-family Benjamini-Hochberg (q=0.10) — G4 ledger, machine-checked

Run by this task via `moonshot/eval.py::benjamini_hochberg` over ALL 68 registered raw p-values in `experiments.jsonl` (E1a–g, E2a–x, E3a–l, E4a–u, E6a–d; infra/repro/pilot rows carry no p-value and are excluded per convention). Result IDENTICAL to Skeptic V-iter2's machine + independent reimplementation:

| | Rows |
|---|---|
| **SURVIVE (8)** | E1g (4.55e-5, adj 0.0020) · E1a (5.73e-5, adj 0.0020) · E6a (2.45e-3, adj 0.0488) · E3h (2.87e-3, adj 0.0488) · E1f (6.66e-3, adj 0.0689) · E3g (7.05e-3, adj 0.0689) · E2l (7.93e-3, adj 0.0689) · E2p (8.11e-3, adj 0.0689) |
| Nearest misses | E2t (0.0246) · E2x (0.0250) · E6b (0.0255) · E6d (0.0416) · E2n (0.0503) · E3i (0.061) — all other rows also fall |

**Claim status after applying the pre-registered G2 screens to the BH survivors:**
- **CLAIMABLE (G1–G4 complete): E1a, E1f, E1g (skeptic-corrected framing: auction-avoidance, robust only vs always-auction), E6a (skeptic-corrected framing: recency-corrected base rate + episode persistence, not PSY alpha).**
- Survive BH but NOT claimable: E3g/E3h (effect ~1% < the 2% G2 floor — noise-mining guard), E2l/E2p (binding baseline EWMA failed; the roll21 victory is not a shippable claim).
- This BH pass is INTERIM: the E-SYB battery rows are not yet registered. Sensitivity already checked: survivor set unchanged at m=70 with two non-significant battery rows; re-run `benjamini_hochberg` once the battery verdict lands (iteration-3 item 1) for the FINAL family.

## PRIORITIZED QUEUE — ITERATION 3

1. **E-SYB battery harvest + verdict (0c, first — unblocks the final BH):** GET artifacts for settled jobs 2025-08/09/11, score vs the pre-committed baselines (commit e23900a) through `moonshot/eval.py`, pooled pointwise DM (T=24, NW-HAC lag 6 + HLN) per the pre-registration, register rows, re-run full-family BH (final m). n=4 → verdict carries a mandatory UNDERPOWERED flag; pilot-A reference ratio 1.024.
2. **G5-A — auction-avoidance overlay (WHERE rule; strongest surviving claim):** wire "roll20 forecast < −0.1% ⇒ participate, else skip auction" into procurement-window economics under **hardening cost semantics (uncovered-tons charge; worktree `C:/Users/masho/AppData/Local/Temp/claude/hardening_repro`)**, gates G5(a)–(c) vs buy-now-100%. Frame vs always-auction (the assumption-robust leg); always quote the conservative cell (+0.03 EUR/t, n.s., fee 0.20/+50 bp) beside any headline. Cheap hardening: fetch a real 3M Euribor series and re-run the carry strip to close the 50 bp ambiguity flagged by Skeptic V-E1.
3. **G5-B — regime→timing overlay (corrected design):** rolling-504d recency base rate as the DEFAULT band-width/timing modulator; PSY flag@cv95 + trailing-21d-return direction sign only as a RED episode-persistence latch (never marketed as bubble early-warning). G5(a)–(c) on `src/backtest_e2e.py` windows, hardening semantics. Known power problem (flags at origin on 1.1% of folds) — run in the SAME harness as G5-C so the gated windows share infrastructure.
4. **G5-C — vol→CVaR sizing (wiring, not a claim):** feed EWMA(0.94) variance (champion; GARCH(1,1) indistinguishable) + the conformal-RW band wrap (E3 keeper) into `carbonedge/procurement/optimizer.py`; measure cost/CVaR95 delta vs the current static band feed. No E2 model earned G5, so this ships as engineering QA with measured deltas, NOT as booked alpha.
5. **T5 — EUTL deficit-bands coverage experiment (WHAT axis):** `data/moonshot/eutl_compliance.parquet` (411,516 installation-years): walk-forward calibrated bands on installation/company net position (verified emissions − free allocation); baselines FIRST (persistence, sector-share naive); annual resolution ⇒ tiny n per entity — pre-register modest coverage/pinball hypotheses, expect a floor-setting result.
6. **Morning-report prep:** one honest page — 4 claimable results (E1a/E1f/E1g/E6a with corrected framings), the three closed no-skill families as the headline finding, Sybilion battery verdict (n=4, upper-bound caveat), production recommendation: **rw_drift_log + free conformal wrap bands · EWMA(0.94) vol · auction-avoidance WHERE rule · recency/PSY RED latch WHEN gate → CVaR optimizer, no external forecast dependency.**

**Excluded from queue 3:** E5 fine-tune stays **LOCKED** — the pre-registered unlock rule evaluated FALSE (Exp #6) and was re-derived independently by Skeptic V-iter2. No new E2/E3/E4 model variants (family kill rules applied).

---

## Exp #3 — sybilion-battery-verdict          [status: FAIL — Sybilion does not beat the best pre-committed naive band baseline; n=4, UNDERPOWERED]

*(Iteration-3 queue item 1, 2026-07-05. Harvest of the 3 server-side-settled batch-2 jobs + full-battery scoring + FINAL full-family BH. Spend this task: **0c** — harvest/scoring are free GETs; balance 7,138c unchanged. Completes the pre-registered `E-SYB/exp003` line in `experiments.jsonl` (registered 08:25Z, BEFORE the batch-2 jobs settled/were seen) and closes the E-SYB-pilot PENDING row.)*

**Hypothesis (pre-registered):** Sybilion monthly EUA quantile forecasts (h=6, 19 quantiles p05–p95, production config, `backtest:false`) beat the BEST of 4 naive band baselines (rw_drift_log, rw_drift_arith, seasonal_naive_m12, garch11_log — computed and committed BEFORE submission on identical truncations: d5c040a, e23900a) on CRPS across all settled origins, one-sided DM-HLN.

**Target:** Sybilion skill audit (plan §2.4 rule 9) — the mission's original raison d'être.

**Data (provenance — REAL):** input series `eu_ets_monthly_prices.json` (134 real monthly closes, validated Exp #0; NOT the banned `data/raw/eua_prices_monthly.json`); realized targets 2025-09..2026-05 from the same validated series (actuals-alignment verified independently by Skeptic V-iter2). Origins = the ONLY 4 API-feasible fully-scorable truncations (Exp #3a: the API rejects any series whose last point is >12 months old; 18 of 21 spec origins unsubmittable; 12-origin verdict floor unreachable): 2025-08 (train 125), 2025-09 (126), 2025-10 (127, pilot A), 2025-11 (128). 4 × 6 = **24 pointwise monthly scores**.

**Harvest (this task):** jobs 88f5874d (2025-08), a3712283 (2025-09), 8322a900 (2025-11) fetched settled with **0 validation issues** each (6 months × 19 monotone finite quantiles); artifacts → `data/moonshot/sybilion_battery/origin_<origin>.json`; `job_settled` events appended to the spend log. Costs 393/387/392c (already billed at settle, before this task).

**Metrics (per-origin mean CRPS; * = best on that origin):**

| origin | sybilion | rw_drift_log | rw_drift_arith | seasonal_naive_m12 | garch11_log | syb cover80 |
|---|---:|---:|---:|---:|---:|---:|
| 2025-08 | 6.742 | 4.949 | 4.117* | 5.199 | 4.846 | 2/6 |
| 2025-09 | 5.949 | 5.656 | 4.026* | 4.965 | 5.529 | 3/6 |
| 2025-10 | 4.632 | 6.791 | 4.683 | 4.523* | 6.653 | 4/6 |
| 2025-11 | 3.671* | 8.949 | 6.673 | 4.132 | 8.813 | 5/6 |
| **pooled** | **5.248** | 6.586 | 4.875 | **4.705** | 6.460 | **0.583** |

**Best baseline = seasonal_naive_m12 (4.705) → CRPS ratio syb/best = 1.1156 (+11.6% WORSE).** Supporting: MASE(p50) syb 2.018 vs seasonal 2.026 (tie); pinball p50 syb 3.346 vs seasonal 3.359 (marginally better); pinball p10/p90 syb 1.509/1.692 vs best-in-set 1.207/1.309 (worse); **80% coverage syb 0.583 — OUTSIDE the [0.72, 0.88] gate (undercovered)** while all baselines sit at 0.917–1.000 (overcovered).

**Inference (pre-registered):**
- **Primary — pooled pointwise DM (T=24, NW-HAC max_lag=6, HLN, h=6), one-sided both directions:** vs seasonal_naive_m12 p(syb better) = **0.791** / p(baseline better) = 0.209; vs rw_drift_arith 0.583/0.417; vs rw_drift_log 0.275; vs garch11_log 0.293. Nothing significant in either direction at n=24 — but the sign is against Sybilion vs both competitive baselines.
- **Secondary — per-origin mean-CRPS DM: NOT COMPUTABLE** (HLN requires h < T; h=6, T=4) — exactly the failure mode pre-documented in the registration ("errors at n=4 with h=6 — documented"). Registered as ledger row E-SYB-b (NaN, counts toward BH m, never rejects).

**Descriptive (no inference at n=4):** Sybilion CRPS improves monotonically with origin recency (6.74 → 5.95 → 4.63 → 3.67) and is best-in-set only on 2025-11. Content of the loss: the median point path roughly TIES the best naive (MASE/pinball-p50), but the bands are too NARROW (cover80 0.583) — the CRPS deficit is overconfident band width, not point accuracy. Consistent with Exp #5/#6: on this series calibrated WIDTH is the whole game, and naive+empirical quantiles already solve it.

**Gates:**
- **G1 ✓** — artifacts validated (0 issues); actuals aligned to the validated monthly series (V-iter2 0-diff); baselines committed pre-submission (git timestamps verified by V-iter2); truncation protocol leak-free on our side; the remaining contamination channel (Sybilion signal-retrieval/pretraining lookahead over the realized path) is ONE-WAY — it could only help Sybilion — so the FAIL is a-fortiori conclusive (same frame as the Chronos-2 FAIL, Exp #6). NOTE: these ≤11-month-old origins carry HIGHER recency-contamination risk than the banned 2021–2024 origins (pre-registered caveat) — irrelevant to a FAIL.
- **G2 ✗ + UNDERPOWERED** — effect in the WRONG direction (ratio 1.1156; PASS needed <0.98); 24 pointwise scores < the 40-point spec minimum; 4 origins < the 12-origin verdict floor (floor unreachable per Exp #3a, not by budget choice).
- **G3 ✗** — raw p=0.791 (E-SYB-a) into the BH family; final family below.
- **G4 n/a** — halves/chunks meaningless at n=4; recency trend recorded descriptively only.
- **G5 n/a** — nothing to ship. Production consequence: the CarbonEdge band feed needs NO external forecast dependency — rw_drift_log + free conformal wrap (Exp #6 keeper) is the honest band stack.

### VERDICT (mandatory line)

**SYBILION: FAIL (CRPS ratio 1.116 vs best naive seasonal_naive_m12, pooled DM p=0.791, n=4, UNDERPOWERED)**

Framing per the pre-registration and Exp #3a: a PASS here would have been upper-bound-only (recency contamination); the FAIL at n=4 is conclusive enough for tonight — Sybilion could not beat pre-committed naive bands even with every potential lookahead advantage, on the 4 most-contamination-favorable origins available. Under the superseded D4 spec floor (<8 origins) this cell would read INCONCLUSIVE—BUDGET; the binding re-registration (08:25Z, post API-recency discovery) defines this n=4 battery as the final test with the mandatory UNDERPOWERED flag. Battery total spend: **1,583c (EUR 15.83)** — pilot A 411c + batch-2 393/387/392c; this task 0c; balance 7,138c (headroom 4,138c above the hard floor; no further submissions).

### FINAL full-family Benjamini-Hochberg (q=0.10) — m=70, now-final family

Run via `moonshot/sybilion_battery_final_bh.py` (collects every registered raw p from `experiments.jsonl`: E1a–g, E2a–x, E3a–l, E4a–u, E6a–d + E-SYB-a; E-SYB-b enters as NaN) → `moonshot/sybilion_battery_final_bh.json` + `.log`:

| | Rows |
|---|---|
| **FINAL SURVIVORS (8)** | **E1g (4.55e-5, adj 0.0020) · E1a (5.73e-5, adj 0.0020) · E6a (2.45e-3, adj 0.0502) · E3h (2.87e-3, adj 0.0502) · E1f (6.66e-3, adj 0.0709) · E3g (7.05e-3, adj 0.0709) · E2l (7.93e-3, adj 0.0709) · E2p (8.11e-3, adj 0.0709)** |
| Nearest misses | E2t (0.0246) · E2x (0.0250) · E6b (0.0255) · E6d (0.0416) · E2n (0.0503) · E3i (0.061) |

Survivor set IDENTICAL to the interim m=68 pass — the battery rows change nothing (exactly as V-iter2's m=70 sensitivity predicted). **Final claim status (after the pre-registered G2 screens): CLAIMABLE = E1a, E1f, E1g (auction-AVOIDANCE framing, robust only vs always-auction), E6a (recency-base-rate + PSY-persistence-latch framing).** E3g/E3h survive BH but stay unclaimed (<2% effect floor); E2l/E2p survive but their binding baseline (EWMA) comparison failed. The Sybilion battery FAIL joins the closed no-skill families (conditional vol vs EWMA, classical bands, foundation-model bands): **nobody in the comparison set — commercial API, foundation model, classical stats — beats naive bands on this series.**

**Wall-time:** ~12 min (harvest <1 min; scoring <1 min; BH + registration + entry ~10 min).

**Lesson → next action:**
1. The Sybilion axis is CLOSED for tonight: the API is a live-forecasting product (12-month recency wall), the feasible battery is tiny by construction, and on it the product prices in NO advantage over a seasonal naive with empirical quantiles. Do not spend the remaining 4,138c headroom; any future audit must be prospective (submit at the real origin, wait for realization).
2. Sybilion's band-width overconfidence (cover80 0.583) vs its decent point path suggests that IF the API is ever revisited, a conformal re-calibration wrap over its quantiles is the first experiment — same fix that made rw_drift bands the production choice.
3. The FINAL BH family (m=70) is closed for tonight; the morning report should quote the 8-survivor set with the 4 claimable results and the closed-family headline.

---

## Exp #10 — t5-deficit-bands (T5, WHAT axis)          [status: PASS — T5a coverage gate + T5d/T5e survive BH; sector-trend FAIL; deterministic fa component quantified]

*(Iteration-3 queue item 5, 2026-07-05. Pre-registered in `experiments.jsonl` (row id `T5/exp010`) BEFORE any model run; script `moonshot/experiments/exp010_deficit_bands.py` → `exp010_baselines.json` (written after PASS 1, before any model was evaluated — iron rule 3), `exp010_results.json`, `exp010_stdout.log`, `exp010_full_family_bh.json`. Deterministic end-to-end: identical numbers on immediate rerun.)*

**Hypothesis:** Walk-forward calibrated bands on the installation-level EU-ETS net compliance position `net(i,T) = verified_emissions(i,T) − free_allocation(i,T)` are coverage-calibrated when built as persistence × pooled empirical year-over-year emission-ratio quantiles, and modestly improvable over naive baselines. MODEST floor-setting experiment by design: annual resolution ⇒ inference clustered on 10 target years, pre-flagged UNDERPOWERED.

**Target:** T5 (WHAT axis) — the volume/deficit side of procurement, where deterministic-schedule knowledge lives. Horizon = next compliance year (h=1 annual).

**Data (provenance — REAL):** `data/moonshot/eutl_compliance.parquet` (Infra D3: euets.info EUTL Union-Registry dump Oct-2024, validated vs independent EEA aggregate to worst dev 0.040%). Stationary installations only (aircraft + maritime dropped): 16,337 installations, verified emissions 2005–2023, free allocation 2005–2025 (2024/25 fa = real published allocation tables). fa NaN → 0 for ve-reporting installation-years (no allocation rows = no free allocation; e.g. phase-4 power). **No company-level leg — the panel carries no account-holder/company id; installation-level only (documented limitation).**

**Protocol (decision-time discipline):** pooled-entity walk-forward, OOS target years **2014–2023 (10 clusters, 95,260 pooled installation-year forecasts)**. Eval pair (i,T) requires ve(i,T) and ve(i,T−1) reported with ve(i,T−1)>0 — zero/absent-base pairs excluded and counted (≈550–670/yr; scope condition: bands are conditional on continued reporting; entry/exit is not forecast). Calibration for target T = ALL pooled YoY ratio pairs with pair-target year s ≤ T−1 (s ≥ 2006, expanding: 80k → 167k pairs); leakage enforced per target year via `eval.assert_features_at_origin` on pair years. Bands = 19 quantiles p05–p95; all scoring through `moonshot/eval.py` (`crps_quantile` primary for bands, MAE for point legs, `band_coverage`/`pinball_loss` secondary). **Inference (pre-registered): DM one-sided NW-HAC+HLN on per-target-year MEAN loss differentials (T=10, h=1, lag 0; lag-1 sensitivity) — pooled pointwise DM deliberately NOT used (cross-sectional common shocks would fake n≈95k independence).**

**Models & baselines (baselines b0/b1/m0 computed and dumped to `exp010_baselines.json` BEFORE b2/m1/m2 — iron rule 3):**
- b0 naive net persistence: `net(T−1)`; b1 fa-aware persistence: `ve(T−1) − fa(T)` (only change: the KNOWN allocation schedule); b2 sector-trend: `ve(T−1)·g_s(T−1)`, g_s = sector-sum growth (T−2→T−1), ≥30 pairs else global.
- m0 log-Gaussian persistence band: `ve(T−1)·exp(z_τ·σ_log) − fa(T)`, σ_log from calibration log-ratios; m1 pooled empirical-ratio band: `ve(T−1)·Q_τ(ratios) − fa(T)` (zero-target ratios included); m2 size-conditional: m1 with ratios bucketed by base-year ve in [0,10kt)/[10kt,100kt)/[100kt,∞) (pre-registered fixed cuts).

**Metrics (pooled over 95,260 OOS points; tons of net position; p = year-clustered one-sided DM-HLN, T=10, lag 0):**

| Leg | Metric | Model | Baseline | Ratio | p | Wins /10 | Verdict |
|---|---|---:|---:|---:|---:|---:|---|
| T5b | MAE | b1 27,208 | b0 29,270 | 0.9296 | 0.0250 | 9 | raw pass; **falls at BH m=74** — kept as ARITHMETIC, not statistics |
| T5c | MAE | b2 28,445 | b1 27,208 | 1.0454 | 0.877 | 2 | **FAIL** |
| T5d | CRPS | m1 23,040 | m0 40,106 | **0.5745** | **2.87e-9** | 10 | **PASS + BH ✓** |
| T5e | CRPS | m2 21,929 | m1 23,040 | **0.9518** | **2.37e-4** | 10 | **PASS + BH ✓** |

**T5a coverage gate (registered PASS bands: cov80 ∈ [0.72,0.88], cov90 ∈ [0.85,0.95]): PASS** — m1 pooled cov80 = **0.8020**, cov90 = **0.9041**; every single year in-band (cov80 range 0.759 (2021, phase-transition year) – 0.827; cov90 0.873–0.920). m2 similar (0.808/0.914). m0 over-wide at 80% (0.894) yet catastrophic on tail pinball — see skeptic verdict. Pinball pooled (p10/p50/p90): m1 9,066/13,410/9,661 vs m0 10,500/13,604/**29,293** — the Gaussian upper tail is 3× worse; the fat right tail of emission rebounds is where the Gaussian dies.

**Gates:**
- **G1 ✓** — leakage asserts green every target year; quantile matrices finite + monotone by construction (asserted); shuffled-bucket control (seed 42): m2 with permuted calibration bucket labels collapses to m1 exactly (pooled ratio vs m1 = 1.0003) — the size-conditional skill is real conditioning, not mechanics.
- **G2 ✓ (T5d/T5e)** — effects −42.6% / −4.8% ≥ 2% floor on 95,260 pooled points (honest n = 10 year-clusters, pre-flagged). T5b −7.0% clears the effect floor but not BH (below). T5c fails outright.
- **G3** — full-family BH q=0.10 re-run at **m=74** (the m=70 family of Exp #3 + T5b/T5c/T5d/T5e; `exp010_full_family_bh.json`): **T5d survives (adj p=2.1e-7 — smallest adjusted p of the night), T5e survives (adj p=4.4e-3); T5b falls (adj p=0.135); prior 8-survivor set {E1a,E1f,E1g,E2l,E2p,E3g,E3h,E6a} UNCHANGED** → tonight's survivor set is now 10 rows.
- **G4 ✓ (T5d/T5e)** — temporal halves both positive: T5d +46.4%/+38.0%, T5e +7.4%/+2.2% (H2 thinner — 2021+ has fewer, larger installations); win counts 10/10 both; hyperparameter steps: m2 cuts {5kt,50kt} → ratio 0.95197 and {20kt,200kt} → 0.95186 (no flip); m0 σ winsorized at 1%/99% improves m0 by 15.4% but m1 still beats the winsorized m0 by ~32% (0.5745/0.8464) — T5d is not a straw-man artifact of outlier-inflated σ, though the effect size shrinks under a fairer Gaussian.
- **G5 — not attempted (by design):** this axis feeds the deficit-forecast input of the CVaR optimizer; the economic translation belongs to the G5-A/B/C harness work (queue items 2–4), not to a first floor-setting pass.

**Deterministic forward component (the queue-mandated arithmetic-vs-band statement):**
1. **Translation invariance:** given the published allocation `fa(T)`, the net-position band IS the emissions band shifted by a known constant — pinball/CRPS/coverage identical by construction (all bands here are built exactly that way). The deficit-band problem reduces to an emissions-band problem plus arithmetic.
2. **Variance decomposition (per-year, cross-sectional):** var(Δve)/var(Δnet) ≈ 0.86–1.01 in every year; var(Δfa)/var(Δnet) ≈ 0.01–0.10 except **2021 = 0.30** (phase-3→4 reallocation). The stochastic content of the net position is essentially ALL emissions; the allocation term is small-but-perfectly-known (Δfa ≠ 0 for 53–90% of installations every year — the phase-3 cross-sectoral correction factor and phase-4 LRF move almost everyone annually).
3. **Ignoring the known term costs 7.0% MAE pooled** (T5b), concentrated where the schedule jumps: 2021 ratio 0.742 (−26%), ordinary years −2 to −6%, 2020 ≈ 0 (1.004). This gain is arithmetic — it needs no significance test to be used; its clustered DM p (0.025) simply cannot clear a 74-row BH family at n=10 clusters.
4. **Forward path is REAL data through 2025:** panel aggregate free allocation (stationary) 862 Mt (2013) → 643 (2020) → 546 (2021) → 537 (2023) → **517.5 (2024) → 516.6 (2025)** — published tables, not forecasts. Post-2025 the schedule is regulation knowledge (stated, not modeled): cap LRF 4.3%/yr 2024–2027 → 4.4%/yr 2028–2030, rebasing −90 Mt (2024) and −27 Mt (2026), CBAM-sector free-allocation phase-out 2026–2034. **Caveat:** phase-4 fa in EUTL is ex-post (activity-level changes adjust allocations), so "fa(T) known at decision time" slightly flatters b1 in 2021–2023 — read the T5b gap there as an upper bound of the ex-ante arithmetic gain.

**Skeptic verdict:** The claims are deliberately humble and the two that survive BH are about band SHAPE, not foresight. T5d's −42.6% says only that annual installation emission ratios are violently non-Gaussian (fat-tailed, right-skewed: shutdown halvings and restart doublings) — a log-Gaussian band is the wrong parametric family, and even the winsorized-σ repair leaves it 32% behind; this mirrors the price-axis finding (empirical/conformal tails > Gaussian tails) on a completely different data type. T5e's −4.8% is genuine conditioning (small installations are relatively far more volatile; pooled quantiles over-cover big ones and under-cover small ones) and its shuffle control kills it exactly. T5a is the practically valuable result: the SIMPLEST imaginable machinery — last year's emissions × pooled historical ratio quantiles minus the published allocation — is honestly calibrated at both 80% and 90% pooled AND year-by-year, including through the 2021 phase break. No model here forecasts the direction of emissions any better than persistence (T5c's sector signal is noise at installation level, 4th such fail tonight); what is forecastable is the WIDTH of the uncertainty, and the allocation side needs no forecasting at all. Scope honesty: installation-level only (no company aggregation possible in this panel), conditional on continued reporting, tons-weighted metrics dominated by large emitters, and n=10 year-clusters for all inference.

**Wall-time:** compute 2 s; end-to-end (exploration, registration, script, entry) ≈ 45 min.

**Lesson → next action:**
1. Production deficit-band recipe for the decision engine: `deficit_band(i,T) = ve(i,T−1) × size-bucket empirical ratio quantiles − published fa(i,T)` — data-cheap (two numbers per installation + pooled ratio table), calibrated, and the fa term is pure lookup. Wire as the WHAT-side input to the CVaR optimizer alongside the E3 conformal price bands.
2. The WHAT axis follows the night's master pattern: distribution calibration is winnable, point/direction skill is not. Stop looking for installation-level emission direction signals (persistence + calibrated width is the honest product).
3. Company-level bands need an ownership mapping (EUTL account holders) — future data task, not tonight.
4. Final BH family for the morning report is now m=74 with 10 survivors ({E1a,E1f,E1g,E2l,E2p,E3g,E3h,E6a} + T5d,T5e); claimables gain T5a (calibration gate) + T5d/T5e (band shape/conditioning). T5b ships as arithmetic guidance, never as booked alpha.

---

## Exp #8 — g5a-avoidance (E1 G5-A, WHERE-axis economics)          [status: DONE — carry ambiguity CLOSED (E8a survives REAL-Euribor carry); avoidance leg robust everywhere (E8b); composed plan FAILS G5(a) on the timing layer, PASSES G5(b) CVaR95]

*(Iteration-3 queue item 2, 2026-07-05. Pre-registered as `G5A/exp008` in `experiments.jsonl` (5 BH rows E8a–E8e) BEFORE any run. Script `moonshot/experiments/exp008_g5a_avoidance.py` → `exp008_results.json` + `exp008_stdout.log` + decomposition addendum `exp008_decomposition.log` + BH pass `exp008_bh.log`; hardening-engine plan dump `moonshot/experiments/exp008_dump_plans_hardening.py` (must run from the hardening worktree root) → `exp008_hardening_plans.json`. Skeptic-mandated framing applied throughout (V-E1): this is an auction-AVOIDANCE overlay; the vs-always-secondary leg is the fragile one; the conservative cell is quoted beside every headline.)*

**Hypothesis:** The pre-registered avoidance rule ("roll20 carry-adjusted-discount forecast < −0.1% ⇒ participate in auction, else buy secondary") survives (a) replacement of the DFR carry proxy by the REAL 3M Euribor — closing the 50 bp carry ambiguity that Skeptic V-E1 flagged as the E1g fragility — and (b) translation into procurement-window economics under HARDENING cost semantics (uncovered-tons charge), gates G5(a)–(c) vs buy-now-100% AND vs always-auction execution of the same plan.

**Target:** T-auction economic (E1 → G5-A). The signal itself is unchanged and was NOT re-tested (E1a stands); only its economics are hardened and composed.

**Data (provenance — ALL REAL):**
- `data/moonshot/auction_discount_dataset.parquet` (987 validated-era auctions 2021-10-18..2026-05-29) + `daily_drivers.parquet` prior-day settles/DFR — identical folds to exp002 (min_train=150, step=1, h=1 → **837 OOS folds 2022-07-04..2026-05-29**).
- **NEW: ECB Data Portal 3M Euribor**, series `FM.M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA` (monthly average of daily closes, percent p.a., 1994-01..2026-06), fetched 2026-07-05 from `https://data-api.ecb.europa.eu/service/data/FM/M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA?format=csvdata`, committed at `data/moonshot/raw/ecb_euribor3m_monthly.csv`. The daily key 404s on the ECB API and FRED's Euribor route serves a bot-wall — monthly is the fetchable real series, adequate for a slow carry rate. **Decision-time rule: an auction in month M uses the value of month M−1** (a monthly average is only fully known once the month ends) — strictly prior, leak-free by construction (asserted).
- `eu_ets_monthly_prices.json` (validated, Exp #0) feeds the hardening engine's plans only; the banned `data/raw/eua_prices_monthly.json` untouched.

**Replication guards (run FIRST, both at 1e-9):** same-day-S*/fee-0.05 economics == `exp002_results_validated.json` (+0.156825) and prior-day == `exp002_econ_priorday.json` (+0.105154) — landed E1g numbers reproduce exactly before any new number; per-auction rolling roll20 == walk-forward roll20 on all 837 folds (0-diff).

**PART A — the realized Euribor−DFR spread and the carry-hardened grid (signal held FIXED at the pre-registered DFR-based roll20, skeptic convention):**

Realized 3M-Euribor−DFR spread over the 837 OOS auctions: **mean −0.8 bp, median −1.6 bp, range [−36.0, +67.8] bp** (by year: 2022 +10.6 / 2023 −2.4 / 2024 −7.3 / 2025 −1.9 / 2026 +7.0). **The skeptic's +50 bp systematic stress scenario did not materialize** — over this era the DFR was an essentially unbiased proxy for the money-market carry (hiking-cycle anticipation and cutting-cycle anticipation cancelled).

| carry | convention | fee | rule mean EUR/t (all 837) | per-part | win | p vs always-sec | p vs always-auction |
|---|---|---:|---:|---:|---:|---:|---:|
| DFR (landed E1g) | prior-day | 0.05 | +0.1052 | +0.1960 | 0.59 | 4.55e-5 | 9.0e-17 |
| **Euribor (E8a/E8b)** | prior-day | 0.05 | **+0.1058** | +0.1971 | 0.60 | **4.01e-5** | **2.20e-16** |
| Euribor | prior-day | 0.10 | +0.0789 | +0.1471 | 0.56 | 1.54e-3 | 1.2e-18 |
| **Euribor (conservative)** | prior-day | 0.20 | **+0.0253** | +0.0471 | 0.49 | **0.170 n.s.** | 2.3e-23 |
| Euribor | same-day | 0.05 | +0.1574 | +0.2935 | 0.59 | 7.12e-7 | 3.1e-15 |
| Euribor | same-day | 0.20 | +0.0770 | +0.1435 | 0.54 | 8.38e-3 | 2.2e-21 |

→ **The E1g fragility is now fee-only.** Under real carry the vs-secondary edge is unchanged (+0.106 vs +0.105); it still dies at fee 0.20 (conservative cell, always quoted). The vs-ALWAYS-AUCTION avoidance leg is significant in every cell and *grows* with fee (+0.264 → +0.334 EUR/t) — auctions become strictly more avoidable as participation gets costlier.

**PART B — procurement-window economics under hardening cost semantics.** Hardening worktree engine (`origin/hardening-prototype` @5d87b56): `run_backtest(naive, warmup=48, step_months=1, min_windows=6, seed=42, use_asymptotic_psy=True, allowances=1 Mt, n_paths=4000, start_date=2022-07-01)` on the validated monthly series → 46 plans; eval months restricted to **[2022-07, 2025-11] so every execution month lies inside the registered OOS era → n=41 overlapping windows** (UNDERPOWERED vs the ≥100-fold G2 bar — pre-registered as gate diagnostics; inference weight stays on the 837-fold Part-A rows). Venue execution: plan component at horizon h executes in month m0+h (SPOT → m0; **uncovered tons → m0+6 = the hardening deferred-purchase charge**), tons spread uniformly over ALL auction dates of the execution month; per-date price: rule ⇒ clearing+fee if roll20 < −0.1% else Euribor-carry-adjusted same-day settle S*; always-secondary ⇒ S*; always-auction ⇒ clearing+fee; buy-now-100% ⇒ mean S* of month m0, no fee. DM one-sided NW-HAC lag 6 (horizon=7 window-units) + HLN on per-window unit costs. **Plan mix: 37/41 LUMP_SUM (100% spot now), 3 BALANCED, 1 LUMP_BACK, 0 FREEZE — the uncovered-tons charge is implemented but never binds in this run (no partial-cover plans); that leg of hardening semantics is wired, not exercised.**

Headline block (fee 0.05, Euribor carry), per-window unit costs over n=41:

| strategy | mean EUR/t | CVaR95 (worst 3 windows) |
|---|---:|---:|
| buy-now-100% | **74.3594** | 89.5868 |
| plan + always-secondary | 74.9692 | 89.5868 |
| plan + always-auction | 75.0086 | 90.3979 |
| **plan + rule** | 74.8015 | **89.5217** |

| comparison (savings of rule) | mean EUR/t | pooled % | win | p (one-sided) | conservative cell (fee 0.20) |
|---|---:|---:|---:|---:|---|
| E8c: vs always-auction | +0.2071 | +0.276% | 0.29 | 0.0844 | +0.2669, p=0.0518 |
| E8d: vs always-secondary | +0.1677 | +0.224% | 0.59 | 9.19e-3 | +0.0776, p=0.101 n.s. |
| E8e: vs buy-now-100% (G5(a)) | **−0.4421** | −0.595% | 0.56 | 0.817 | −0.5322, p=0.86 |

DFR-carry sensitivity block ≈ identical (rule vs secondary +0.1665, p=0.0128) — consistent with the ≈0 bp realized spread. **Decomposition of the G5(a) failure** (`exp008_decomposition.log`): the overlay itself contributes **+0.168 EUR/t** on the fixed schedule; the naive timing layer contributes **−0.610 EUR/t**, concentrated in the only 4/41 windows whose plan deviates from buy-now (2023-01 BALANCED −6.73, 2024-01 BALANCED −1.17, **2024-02 LUMP_BACK −14.74** — deferring 100% into the post-crash rebound — 2024-06 BALANCED +1.32). On the **37 LUMP_SUM windows, where the schedule IS buy-now, the overlay alone beats buy-now-100% by +0.0796 EUR/t at win-rate 0.595** (descriptive).

**Gates:**
- **G1 ✓** — two 1e-9 replication guards vs landed artifacts; rolling-signal==walk-forward guard (0-diff, 837 folds); Euribor strictly-prior-month join asserted (`LeakageError` on miss); `r_carry == ecb_dfr/100` unit assert; no new fitted models anywhere (the rule is pre-registered; nothing to shuffle).
- **G2** — Part A: 837 folds ✓; headline +0.1058 clears the G5-lite 2×fee bar (0.10) — barely, as before; the conservative cell does not (that is exactly why it is quoted). Part B: n=41 < 100 ⇒ UNDERPOWERED as pre-registered — E8c/E8d/E8e are gate diagnostics, not standalone claims.
- **G3 ✓** — full-family BH q=0.10 re-run at **m=79** (68 iter-2 rows + E-SYB-a + E-SYB-b(NaN) + T5b–e + E8a–e; machine-checked via `eval.benjamini_hochberg`, `exp008_bh.log`): **E8a survives (adj 9.2e-4), E8b survives (adj ≈1.7e-14), E8d survives (adj 0.0558); E8c (0.0844) and E8e (0.817) fall.** Prior 10-survivor set {E1a,E1f,E1g,E2l,E2p,E3g,E3h,E6a,T5d,T5e} UNCHANGED → **13 survivors**. Sensitivity: +3 n.s. filler rows leave the set unchanged. `G5/exp009` rows are still PENDING — the final family re-run is owed to whoever lands last.
- **G4 ✓ (with the inherited flag)** — window halves both positive for rule-vs-secondary (+0.265/+0.075) and rule-vs-auction (+0.114/+0.296); fee steps 0.05→0.10→0.20 and carry DFR→Euribor flip no signs on the avoidance leg. FLAG (inherited from V-E1 and visible here as the 0.29 window win-rate vs always-auction): the payoff is EPISODIC — the rule mostly matches secondary and wins big only in premium-regime episodes; expect long flat stretches.
- **G5 — the composed verdict this experiment exists for:** **G5(a) vs buy-now-100% FAIL** (E8e p=0.817) — attributable to the naive WHEN layer, not the overlay (see decomposition; the WHEN axis was honestly closed as no-skill in iteration 2, so a composed pass was structurally out of reach and SHOULD fail under an honest forecast). **G5(b) PASS** — CVaR95: rule 89.52 ≤ buy-now 89.59 ≤ always-auction 90.40; the overlay does not worsen (slightly improves) the cost tail. **G5(c) ✓ embedded** — 0.05 fee in every rule/auction execution; conservative fee-0.20 cells computed and quoted beside every headline above.

**Skeptic verdict (self — adversarial replication owed to the next skeptic pass):** What this run adds is narrower and more solid than a naive reading suggests. (1) The carry ambiguity is genuinely closed with real data: the realized Euribor−DFR spread averaged −0.8 bp, so E1g's +0.105 was never a carry-proxy artifact — the V-E1 +50 bp cell modeled a scenario that did not occur; the surviving fragility is the FEE assumption alone. (2) The window-level translation preserves the overlay's value (+0.17 EUR/t on a fixed schedule, CVaR95 not worsened) but the composed plan cannot pass G5(a) because the timing layer has no skill — the 2024-02 LUMP_BACK window alone (−14.7 EUR/t) is a live demonstration of why iteration 2 closed the WHEN axis. The shippable object is therefore UNCHANGED by design: an avoidance overlay on top of whatever schedule the buyer already has, never a reason to change WHEN volume is bought. (3) Remaining unpriced realism: secondary execution at settle assumes zero bid-ask/slippage; auction access requires EEX membership (the fee grid is a proxy for that cost); tons-per-auction is uniform within execution months. (4) Part-B window rows share auctions across overlapping windows — the HAC lag covers the 6-month span, but n=41 means E8d's BH survival (adj 0.0558) should be read as supporting E8a, not as independent evidence.

**Wall-time:** ~70 min (Euribor fetch + registration ~10; hardening plan dump 46 windows ~3 min compute; exp008 runs <1 min; decomposition + BH ~5; entry ~20).

**Lesson → next action:**
1. E1g can now be quoted with real carry and without the carry asterisk: **+0.106 EUR/t vs always-secondary (p=4.0e-5), +0.264 vs always-auction (p=2.2e-16), conservative fee-0.20 cell +0.025 n.s.** — the morning report should use exactly this triplet.
2. Composed G5(a) requires a WHEN layer with actual skill, which the night proved does not exist in our set — do not spend further iterations trying to pass G5(a) by re-arranging schedules; ship the overlay standalone (per-auction decision; data needs: last 20 auction discounts + prior-day settle + any money-market rate — DFR and Euribor are interchangeable at ≈0 bp realized spread).
3. The uncovered-tons semantics are wired into the window harness but untested by real FREEZE plans (naive engine produced none) — if G5-B/G5-C produce FREEZE windows, reuse `exp008_g5a_avoidance.part_b` so the charge finally binds.
4. Final BH: family is m=79 with 13 survivors after this task; re-run once `G5/exp009` registers its rows.

---

## Exp #9 — g5bc-overlay-sizing (G5-B regime overlay + G5-C vol/band wiring, ONE shared harness)          [status: DONE — G5 NOT PASSED (expected); wiring QA delivered: the CVaR engine is nearly band-feed-INSENSITIVE]

*(Iteration-3 task Q3 (queue items 3+4), 2026-07-05. Pre-registered in `experiments.jsonl` ("G5/exp009") BEFORE the run, incl. arms, window grid, latch definition, DM convention and all 9 BH rows. Script `moonshot/experiments/exp009_g5bc_overlay_sizing.py` → `exp009_results.json` + `exp009_stdout.log`. Wall: 68 s compute.)*

**FRAMING (per queue spec): ENGINEERING QA / composition round — NOT booked alpha.** No E2 vol model earned G5 (Exp #4: nothing beats EWMA(0.94)); the E3 conformal wrap is sub-effect-floor plumbing (Exp #6). The E6 overlay ships in its skeptic-CORRECTED form: rolling-504d recency base rate as the DEFAULT band-width modulator; PSY flag@cv95 + trailing-21d-return sign ONLY as a RED episode-persistence latch — never marketed as bubble early-warning.

**Hypotheses:** G5-B — the corrected regime overlay improves procurement-window economics vs buy-now-100% and vs the unmodified agent. G5-C — feeding EWMA(0.94) variance / split-conformal RW bands into `carbonedge/procurement/optimizer.py` instead of the static trailing-24m Gaussian band feed changes realized cost / CVaR95 (measured deltas).

**Data (provenance — ALL REAL):** `eu_ets_monthly_prices.json` (134 monthly closes, Exp #0 provenance; byte-identical to the hardening worktree copy, md5-verified) for prices/windows; `data/moonshot/daily_drivers.parquet::eua_settle` (Infra D2, 2,848 real trading days) for all daily signals (PSY flags, recency base rate, trailing-21d direction, EWMA variance). Banned monthly JSON not touched.

**Harness (shared by both queue items):** the `src/backtest_e2e.py` window grid — warmup=60, step=3, full h=6 realization → **23 windows, eval dates 2020-04..2025-10 (quarterly)** — executed through the **hardening engine** (worktree @5d87b56): `run_decision_agent` → CVaR optimizer (n_paths=4000), realized costs via `_realized_cost_for_plan` **with the uncovered-tons charge** (mandatory G5 semantics), asymptotic-PSY runtime switch, seed 42, PYTHONHASHSEED=0 (the driver-monitor seeding uses `hash(str)` — reproducibility requires it), tons = 1,000,000 (representative). **Repro guard: hardening `run_backtest(naive, warmup=60, step=3)` per-window realized agent costs match the harness base arm on all 23 common windows with max |diff| = 0.0** — the harness IS the hardening harness.

**Arms** (buy-now + base computed and printed FIRST — iron rule 3):
- `buy_now` — 100% at spot (G5 baseline).
- `base` — current static band feed (`make_random_walk_forecast`: RW-drift mean, trailing-24m Gaussian z80 bands).
- `B` — base bands, log-spread ×(1+p_rec); p_rec = Laplace (k+1)/(n+2) rate of "PSY episode within 21d" over the 504 most recent RESOLVED daily labels (embargo 21d); RED latch = flag@cv95 (tail 504, min-window 45, cv95 = 0.6332 re-derived vs registered 0.633; exp007 kernel copied verbatim — skeptic-verified vs statsmodels at 1.4e-14) AND trailing-21d log-return > 0 → engine-verbatim FREEZE plan (25% "NOW", 75% uncovered → charged at realized h6 by the hardening semantics).
- `C_ewma` — RW-drift mean, bands = mean·exp(±1.2816·√(21h)·σ_EWMA) with EWMA(0.94) on daily log-returns ≤ origin (exp004 `ewma_var` convention).
- `C_conf` — split-conformal RW band feed (exp006 keeper): value/low/high = spot·exp(Q_{0.5/0.1/0.9}(e)), e_i = log P[i+h] − log P[i] monthly, i+h ≤ origin, (n+1)-adjusted order statistics.
- `BC` — C_conf bands ×(1+p_rec) + RED latch (the composed system).

**Metrics (23 windows; EUR/t; DM = `moonshot/eval.py` one-sided 'less', horizon 2 fold units, HLN):**

| Arm | mean cost/t | vs buy-now (EUR/t) | win | CVaR95 | p vs buy-now | p vs base | G5(a) | G5(b) | G5(c) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| buy_now | 65.648 | — | — | 89.685 | — | — | — | — | — |
| base | 66.075 | −0.427 | 0/23 | 89.808 | 0.933 | — | ✗ | ✓ | ✗ |
| B | 65.827 | −0.180 | 0/23 | 89.808 | 0.846 | 0.152 | ✗ | ✓ | ✗ |
| C_ewma | 65.827 | −0.180 | 0/23 | 89.808 | 0.846 | 0.152 | ✗ | ✓ | ✗ |
| C_conf | 65.827 | −0.180 | 0/23 | 89.808 | 0.846 | 0.152 | ✗ | ✓ | ✗ |
| BC | 65.827 | −0.180 | 0/23 | 89.808 | 0.846 | 0.152 | ✗ | ✓ | ✗ |

**G5 verdict: NOT PASSED for any arm** — (a) fails everywhere (all mean savings vs buy-now negative; nothing clears the +0.10 haircut, let alone +0.20); (c) fails everywhere (win 0% — the agent ties buy-now at spot on most windows and strictly loses the rest); (b) passes trivially (CVaR95 89.808 ≤ 89.685×1.01 = 90.58, identical across arms). Consistent with Exp #0 ground truth (naive-forecast agent loses to buy-all-now) and with E8e's independent window-level finding from the parallel G5-A task.

**G5-B power problem materialized at its worst (reported, not tortured):** 6.99% of daily observations are flagged, but **0 of the 23 quarterly month-end origins carry a flag** (E[hits] ≈ 1.6 under independence — a 0 draw is within chance) ⇒ **the RED latch never fired and remains UNTESTED at window level**. The recency modulator did vary (p_rec 0.061–0.308 → band widening 1.06–1.31×) and is the only overlay channel that acted.

**THE QA FINDING (what this experiment actually established):** the CVaR allocation is **nearly band-feed-insensitive** on this grid.
1. All four modified arms (B / C_ewma / C_conf / BC) — three genuinely different band constructions plus a widened composite — produced **decision-identical plans on all 23 windows** (per-window costs equal to 4 dp).
2. They differ from `base` on exactly **2 of 23 windows** (2024-01, 2024-04): every variant flipped base's deferral (BALANCED / LUMP-at-h1) to 100%-spot, avoiding base's two 2024 deferral losses — that is the whole +0.247 EUR/t (p=0.152 n.s.) "improvement", a generic more-width→higher-λ→all-spot snap, not feed-specific information.
3. Allocation-level diagnostic on the BALANCED windows (2021-04, 2023-01): all five arms return the **identical** allocation {SPOT 281,472 / h1 267,744 / h3 242,265 / h6 208,519} despite band_width_ratio spanning 0.33–0.71 and risk_lambda 0.25–0.47 — the solution equals the optimizer's front-load-prior candidate (x0 from `front_load_bias`), i.e. it is pinned by the (arm-invariant) driver/structural layers, not by sigma. Remaining 20–21/23 windows vertex-snap to 100% spot.
4. Consequence: swapping EWMA(0.94)/conformal bands into the production feed is **safe** (no window worse than base, CVaR95 unchanged, +0.25 EUR/t n.s. better) and honest (E3's calibration result), but it buys no measurable economics because the engine consumes band width only near the all-spot flip boundary. Any future WHEN/vol overlay must act on **allocation constraints or timing directly**, not via sigma widening.

**Gates:**
- **G1 ✓** — repro guard exact (0.0 vs hardening `run_backtest`); PSY kernel verbatim from the skeptic-verified exp007 code, cv95 re-derived 0.6332 (registered 0.633); all daily signals strictly at-origin (labels embargoed 21d; conformal residuals resolve ≤ origin; EWMA uses last resolved return); no NaN signals at any window.
- **G2** — walk-forward, but n=23 windows (economic-gate convention; far below the 40/100-fold skill conventions — pre-flagged, honest).
- **G3** — n/a: no claims survive to replicate (all arms FAIL G5(a)/(c); all 9 p ≥ 0.152); numbers deterministic + repro-guarded.
- **G4 ✓** — all 9 pre-registered rows in the ledger (4 vs-buy-now and 4 vs-base rows numerically identical by arm-identity — kept, conservative). Full-family BH q=0.10 machine-checked at **m=88** (74-family + E8a–e + these 9): **survivor set {E1a, E1f, E1g, E2l, E2p, E3g, E3h, E6a, E8a, E8b, E8d, T5d, T5e} — unchanged by Exp #9; no G5/exp009 row survives.**
- **G5 ✗** — as tabled. Additionally: **no untouched 12-month holdout exists** (series ends 2026-05, windows reach 2025-10) — the pre-registered one-shot-holdout clause is unsatisfiable and is flagged rather than silently skipped.

**Skeptic-honest verdict:** The composed system does NOT beat buy-now-100% — the mission's central negative reconfirmed on the exact e2e grid, now under uncovered-tons semantics. The genuinely new information is architectural, not statistical: the production CVaR engine routes ~all of its decision variance through the front-load-bias prior and the spot-certainty vertex, so the entire "calibrated bands" production stack (rw_drift_log + conformal wrap, EWMA vol) matters for **reporting honesty** (calibrated uncertainty shown to the user) rather than for cost. The overlay's RED latch is untestable at quarterly cadence (0 fires); testing it requires the engine's daily/weekly cadence path (`cadence_ticks_per_month`), which is a different (bigger) experiment.

**Wall-time:** 68 s compute; ~50 min incl. design, pre-registration, diagnostics, entry.

**Lesson → next action:**
1. Ship the feed swap (EWMA vol + conformal bands) as a no-risk honesty upgrade; do NOT present any EUR number with it (p=0.152, and the delta is 2 windows).
2. Vertex-snapping is the binding constraint on ALL WHEN/sizing work: overlays must modify `AllocationConstraints`/`front_load_bias`/cadence, not sigma. Record this in the morning report as the architectural takeaway of the G5 round.
3. The RED latch stays a design (E6 corrected form) with zero window-level evidence either way — do not book it, do not kill it; a daily-cadence backtest is the decisive (future) test.
4. Process note for the final BH: exp007's ledger p-values (E6a–d) are registered as a prose string in `experiments.jsonl` — machine collection of `bh_family_pvalues` dicts MISSES them; merge E6a–d from the EXPERIMENTS.md ledger table (done manually here; m=88 current).

---

## Skeptic V-iter3 — FINAL adversarial replication of Exp #3 / #8 / #9 / #10 + final full-family BH (m=88)          [status: DONE — every headline number CONFIRMED (0 failed checks); ONE decomposition CORRECTION in Exp #8]

*(Iteration-3 task V1, 2026-07-05. Fresh code path: `moonshot/experiments/skeptic_iter3.py` → `skeptic_iter3.json` + `skeptic_iter3_stdout.log`. Pinball/CRPS/coverage/MASE, NW-HAC(Bartlett)+HLN Diebold-Mariano and Benjamini-Hochberg all re-implemented in-file; NO imports from `moonshot/eval.py` or any experiment script on verification paths. The GARCH battery baseline was re-FIT through `arch` (that is the registered baseline definition). Sybilion spend: 0c.)*

**(a) Exp #3 battery verdict — CONFIRMED, incl. the alignment the task feared.**
- **Forecast-months-vs-actuals alignment verified on the artifacts themselves** (not via the baselines file): every origin's `forecast_series` contains exactly the months origin+1..origin+6, never the origin month; realized targets recomputed from the validated `eu_ets_monthly_prices.json` match the pre-committed baseline file to 1e-12; `train_len` == index(origin)+1 on all 4 origins.
- Fresh CRPS on the stored quantile grids: Sybilion pointwise-exact on all 24 points (per-origin 6.7416 / 5.9491 / 4.6320 / 3.6710). **All four baselines rebuilt from scratch on the same truncations** — rw_drift_log / rw_drift_arith / seasonal_naive_m12 pointwise 0-diff; garch11_log refit max|diff| 1.7e-4 (optimizer tolerance). Pooled 5.2484 vs best 4.7047 (seasonal), ratio **1.1156** exact; cover80 = 14/24 = 0.5833 exact; MASE(p50) 2.0180 exact.
- **Pooled DM inputs verified end-to-end:** re-concatenating the fresh per-origin pointwise CRPS in chronological origin order and running a hand-rolled NW-HAC(lag 6)+HLN(h=6) DM reproduces p(syb better)=0.7909 vs seasonal (0.5830 vs rw_arith) exactly; nothing significant in either direction. HAC-lag sensitivity (skeptic-only): lag 12 → p=0.785, lag 23 (=T−1) → p=0.841 — the FAIL is lag-choice-invariant.
- E-SYB-b "not computable": CONFIRMED — h=6 ≥ T=4 violates the HLN precondition h < T (eval.py raises), exactly the pre-documented failure mode. **VERDICT LINE STANDS: SYBILION FAIL (ratio 1.116, p=0.791, n=4, UNDERPOWERED).**

**(b) Exp #8 G5-A — Part A CONFIRMED exactly; Part B numbers CONFIRMED exactly; decomposition narrative CORRECTED.**
- **Decision-time discipline of the rule verified with independent construction:** own folds (837 OOS, 2022-07-04..2026-05-29), own roll20 (mean of the 20 strictly-prior d_pct; dataset dates strictly increasing, 0 duplicates), own prior-day join (searchsorted strictly before every auction date), own Euribor strip (month-M−1 value asserted STRICTLY PRIOR to the auction month on every row). Participation 449/837 (0.5364) matches.
- Realized Euribor−DFR spread: mean **−0.84 bp**, range [−36.0, +67.8] — exact. **E8a +0.105751 EUR/t, p=4.007e-5 — exact. E8b +0.2640, p=2.205e-16 — exact.** Conservative cell fee 0.20: +0.025285, p=0.1699 n.s. — exact; the avoidance leg grows there (+0.3335, p=2.3e-23) — reproduced. The carry-ambiguity closure is genuine.
- Part B: **uncovered-tons charge audited at both ends** — the hardening worktree (@5d87b56) `_realized_cost_for_plan` charges `uncovered * defer_price` at the furthest realized horizon (code read), the exp008 harness appends the `(m0+6, uncovered_tons)` component to the execution schedule (code read), and the plans dump contains **0 plans with uncovered_tons > 0** ⇒ "wired, never binds" is accurate. Fresh re-execution of all 41 windows from the plans dump: every unit-cost mean/CVaR95 and **E8c p=0.0844 / E8d p=9.19e-3 / E8e p=0.8171 exact**.
- **CORRECTION (the one substantive finding of this pass):** exp008's decomposition classified "deviates from buy-now" by STRATEGY LABEL. But two `LUMP_SUM`-labeled plans (**2024-04, 2024-05**) allocate 100% at **h1** — they execute a month after m0, so their schedule is NOT buy-now. By SCHEDULE, **6/41** windows deviate, not 4/41. The registered totals are unchanged (overlay +0.1677, timing −0.6098 — re-verified to 1e-9), but the attribution splits −0.520 (4 labeled windows) + **−0.090 (2 hidden h1 windows, 15% of the timing drag)**, and the descriptive claim "overlay alone beats buy-now +0.0796, win 0.595, on the 37 fixed-schedule windows" was **diluted by the 2 mislabeled deferral windows**: on the **35 truly schedule-identical (pure-SPOT) windows the overlay alone is +0.1815 EUR/t, win 0.600**. The correction FAVORS the overlay; no registered row, gate or BH outcome changes. Lesson: classify schedules by allocation content, never by the optimizer's strategy string.

**(c) Exp #9 G5-B/C — CONFIRMED on every axis the task listed (same windows, no selection).**
- Window grid independently re-derived (134 months, warmup=60, step=3, h≤6 realized ⇒ indices 60..126 step 3): the landed `per_window` list is exactly this 23-window set, first 2020-04, last 2025-10 — **no window added, dropped or reordered**.
- buy-now arm == raw monthly closes (0-diff on all 23 spots); arm-identity claim verified (B == C_ewma == C_conf == BC per-window costs on 23/23); modified arms differ from base on exactly {2024-01, 2024-04}; 0 uncovered tons anywhere (the FREEZE path stayed unexercised — RED latch never fired).
- Fresh DM on the stored per-window costs reproduces all 9 registered p's (0.9326 / 0.8464×4 / 0.1519×4); fresh means/CVaR95/win-rates confirm buy_now 65.648/89.685, base 66.075 (−0.427, win 0/23), arms 65.827 (−0.180, win 0/23, CVaR95 89.808). G5 gate calls re-derived: (a) FAIL all arms, (b) PASS trivially, (c) FAIL all arms.
- The "0 PSY flags at 23 origins" power failure cross-checked against an INDEPENDENT source — the exp007 episode dating: **none of the 23 window origins falls inside any cv95 episode interval**, so 0 flags is not a wiring bug; p_rec range [0.061, 0.308] confirmed. Stored repro-guard vs hardening `run_backtest` = 0.0; the no-holdout flag is present in meta. The QA finding (band-feed insensitivity) is faithfully represented by the data: three genuinely different band feeds, identical decisions.

**(d) Exp #10 T5 — CONFIRMED via full fresh rebuild from the raw parquet (the heaviest replication of this pass).**
- Own pipeline (pivot → eligibility → pooled calibration pairs → bands → sector trend → coverage → year-clustered DM), no code shared with exp010: pooled n = **95,260** exact; **per-entity leakage probe**: every calibration pair's target year ≤ T−1 asserted for each of the 10 target years (and the (installation, year) key is unique, so no duplicate-row contamination).
- Pooled MAE b0/b1/b2 = 29,270.4 / 27,208.5 / 28,445.0 and CRPS m0/m1/m2 = 40,106.2 / 23,039.9 / 21,929.4 — all exact. **Pooled coverage math re-done from raw indicators: cov80 = 0.8020, cov90 = 0.9041 exact; every year in-band incl. 2021 (0.759/0.873).**
- All four DM rows exact: T5b p=0.02495 (9/10), T5c p=0.8767 (2/10), T5d p=2.867e-9 (10/10, ratio 0.5745), T5e p=2.369e-4 (10/10, ratio 0.9518). 2021 var(Δfa)/var(Δnet) = 0.303 confirmed.
- Adversarial variant of the G1 control: shuffled-bucket at a **different seed (999)** → m2-vs-m1 ratio 1.0002 — the "skill vanishes" control is not a seed artifact.

**(e) FINAL full-family BH (q=0.10, m=88) — CONFIRMED with a fresh step-up implementation.** P-values machine-collected from `experiments.jsonl` (both the `bh_family_pvalues` dicts AND exp007's `bh_family_rows` key — closing the collection gap exp009 flagged) + E-SYB-b as NaN: m=88 exactly. **Survivors (13): E1a, E1f, E1g, E2l, E2p, E3g, E3h, E6a, E8a, E8b, E8d, T5d, T5e — identical to Exp #9's set.** Claimables after the pre-registered G2 screens remain **E1a, E1f, E1g (auction-avoidance framing), E6a (recency+persistence framing)** + T5a/T5d/T5e on the WHAT axis; E3g/E3h stay unclaimed (<2% effect floor), E2l/E2p stay unclaimed (binding baseline EWMA failed), E8d support-only (n=41), G5 rows all FAIL.

**Verdicts per headline claim:**

| Claim | Verdict |
|---|---|
| Exp #3: SYBILION FAIL (ratio 1.1156, pooled DM p=0.791, n=4 UNDERPOWERED); alignment + pre-committed baselines | **CONFIRMED** (artifact-level alignment, fresh CRPS/baselines/DM all exact; HAC-lag-invariant) |
| Exp #3: E-SYB-b not computable | **CONFIRMED** (HLN precondition h < T violated: h=6 ≥ T=4) |
| Exp #8: carry ambiguity closed — E8a survives real Euribor (+0.1058, p=4.0e-5); fragility fee-only (fee 0.20 n.s.) | **CONFIRMED** (independent rebuild exact; strictly-prior Euribor asserted) |
| Exp #8: E8b avoidance leg robust (+0.2640, p=2.2e-16, grows with fee) | **CONFIRMED** |
| Exp #8: window level E8c/E8d/E8e + G5(a) FAIL via timing layer, G5(b) CVaR95 PASS; uncovered-tons charge wired, never binds | **CONFIRMED numerically** (all p's exact; charge audited in code + plans) |
| Exp #8: timing drag "concentrated in the only 4/41 deviating windows"; overlay-only +0.0796 on 37 fixed-schedule windows | **CORRECTED** — 6/41 deviate by schedule (2 LUMP_SUM plans execute at h1); overlay-only on the 35 truly fixed-schedule windows is +0.1815 EUR/t, win 0.600 (dilution removed; favors the overlay; no registered row changes) |
| Exp #9: G5 NOT PASSED all arms; arm identity; 2-window base delta; 0 flags/latches; repro guard 0.0 | **CONFIRMED** (grid no-selection verified; DM/CVaR re-derived; flags cross-checked vs episode dating) |
| Exp #10: T5a coverage gate; T5d −42.6% (p=2.9e-9); T5e −4.8% (p=2.4e-4); T5b arithmetic-only; T5c FAIL | **CONFIRMED** (full fresh rebuild exact; leakage probes green; shuffle control seed-robust) |
| Final BH m=88 → 13 survivors, 4 claimable price-axis results | **CONFIRMED** (fresh step-up identical) |

**Wall-time:** ~55 min (script compute ~3 min; GARCH refits + T5 rebuild dominate).

**Lesson → next action:**
1. The night's ledger is now fully skeptic-verified end-to-end across all three passes (V-E1, V-iter2, V-iter3): every registered number reproduced from fresh code; the only surviving corrections are interpretive (E1g avoidance framing, E6a recency confound, E8e schedule-label attribution) — none reverses a gate.
2. Morning report should quote the E8e decomposition in its corrected form: timing layer −0.610 over **6** deviating windows; overlay-only +0.18 EUR/t (win 0.60) on the 35 schedule-identical windows — and must keep quoting the fee-0.20 conservative cell beside E8a.
3. Strategy labels from the optimizer are not schedules — any future window-level analysis must classify by allocation content (`allocation == {SPOT: need}`), not by the `LUMP_SUM` string.
4. Family m=88 is FINAL for tonight; no rows remain unregistered or pending.

---

=== ITERATION 3 SUMMARY ===          (written 2026-07-05, branch `prediction-moonshot`; FINAL composition round of the overnight loop; every headline below skeptic-verified by V-iter3 with fresh code, 0 failed checks)

## What ran / final status (skeptic-corrected)

| Item | Status | Gates | One-line result (incl. skeptic corrections) |
|---|---|---|---|
| Exp #3 — Sybilion battery verdict (E-SYB) | **FAIL (conclusive at n=4, UNDERPOWERED)** | G1 ✓ G2 ✗ G3 ✗ | Sybilion pooled CRPS 5.248 vs best pre-committed naive (seasonal_naive_m12) 4.705 → **ratio 1.1156 (+11.6% worse), pooled DM p=0.791**; cover80 0.583 (overconfident bands — the loss is band WIDTH, not point accuracy); harvest cost 0c. **V-iter3: CONFIRMED** — artifact-level alignment, fresh CRPS/baselines/DM exact, FAIL is HAC-lag-invariant (p=0.79–0.84); E-SYB-b non-computability (h=6 ≥ T=4) confirmed. |
| Exp #8 — G5-A auction-avoidance economics (WHERE) | **DONE — carry ambiguity CLOSED; G5(a) FAIL via timing layer; G5(b) PASS** | G1 ✓ G3 ✓ (E8a/E8b/E8d survive BH) G5(a) ✗ G5(b) ✓ | Real 3M-Euribor carry (realized Euribor−DFR spread **−0.8 bp** — the V-E1 +50 bp stress never materialized): **E8a +0.106 EUR/t vs always-secondary (p=4.0e-5)**, conservative fee-0.20 cell **+0.025 n.s. (p=0.170)** — always quoted beside it; **E8b +0.264 EUR/t vs always-auction (p=2.2e-16), grows with fee** — the assumption-robust avoidance leg. Window level (n=41, hardening uncovered-tons semantics): composed plan FAILS G5(a) vs buy-now (E8e −0.442, p=0.817) — the drag is the no-skill WHEN layer, not the overlay. **V-iter3 CORRECTION: 6/41 windows (not 4/41) deviate from buy-now by SCHEDULE** (2 LUMP_SUM plans execute 100% at h1); timing −0.610 = −0.520 (4 labeled) + −0.090 (2 hidden); **overlay-only on the 35 truly schedule-identical (pure-SPOT) windows = +0.1815 EUR/t, win 0.600** (the landed +0.0796/0.595 was diluted; correction favors the overlay; no registered row changes). |
| Exp #9 — G5-B/C overlay + sizing (ONE harness) | **DONE — G5 NOT PASSED (expected); QA finding shipped** | G1 ✓ (repro guard 0.0) G5 ✗ | All arms lose to buy-now-100% (base −0.427, overlay/feed arms −0.180 EUR/t; win 0/23; p ≥ 0.846); RED latch fired **0/23** (0 PSY flags at the quarterly origins — within chance; cross-checked vs independent exp007 episode dating). **QA finding: the CVaR engine is nearly band-feed-INSENSITIVE** — B/C_ewma/C_conf/BC decision-identical on 23/23 windows (differ from base on exactly {2024-01, 2024-04}); allocation pinned by the front-load prior/spot-vertex, not sigma. Feed swap (EWMA vol + conformal bands) is safe (+0.247 EUR/t vs base, p=0.152 n.s., CVaR95 unchanged) — ship as honesty upgrade, book no EUR. **V-iter3: CONFIRMED** (grid = complete 23-window set, no selection; arm identity verified; all 9 p's exact). |
| Exp #10 — T5 EUTL deficit bands (WHAT) | **PASS — T5a coverage gate + T5d/T5e survive BH** | G1 ✓ G2 ✓ G3 ✓ G4 ✓ (G5 by design not attempted) | 95,260 OOS installation-years 2014–2023: **cov80 0.8020 / cov90 0.9041, every year in-band** (T5a); empirical-ratio bands beat log-Gaussian **−42.6% CRPS (p=2.9e-9, 10/10 years)** (T5d); size-conditional quantiles −4.8% (p=2.4e-4, 10/10) (T5e); fa-arithmetic −7.0% ships as ARITHMETIC (T5b falls at BH); sector trend FAIL (T5c). **V-iter3: CONFIRMED via full fresh rebuild from raw parquet** (n, MAE/CRPS, coverage, all DM p's exact; shuffle control robust at a different seed). |
| Skeptic V-iter3 — FINAL adversarial pass | DONE — **0 failed checks** | — | Every headline of Exp #3/#8/#9/#10 + final BH m=88 replicated with fresh in-file code (no eval.py imports on verification paths); ONE substantive correction (E8e decomposition, above). Spend 0c. |
| V2 (this task) — morning report + final commit | DONE | — | Final BH independently re-collected from `experiments.jsonl` and re-run through `eval.benjamini_hochberg`: **m=88, 13 survivors, IDENTICAL set** (double-check passed). Live balance probe: 7,138c. `MORNING_REPORT.md` written at repo root. |

## FINAL full-family Benjamini-Hochberg (q=0.10, m=88) — double-checked by this task (machine collection incl. exp007 `bh_family_rows` + E-SYB-b as NaN; identical to Exp #9's and V-iter3's sets)

| | Rows (raw p → BH-adjusted p) |
|---|---|
| **FINAL SURVIVORS (13)** | E8b (2.2e-16 → 1.9e-14) · T5d (2.9e-9 → 1.3e-7) · E8a (4.0e-5 → 1.0e-3) · E1g (4.6e-5 → 1.0e-3) · E1a (5.7e-5 → 1.0e-3) · T5e (2.4e-4 → 3.5e-3) · E6a (2.45e-3 → 0.031) · E3h (2.87e-3 → 0.032) · E1f (6.66e-3 → 0.059) · E3g (7.05e-3 → 0.059) · E2l (7.93e-3 → 0.059) · E2p (8.11e-3 → 0.059) · E8d (9.19e-3 → 0.062) |
| Nearest misses | E2t (0.0246) · E2x (0.0250) · E6b (0.0255) · E6d (0.0416) · E8c (0.0844) — all other rows also fall |

**Final claim status after the pre-registered G2 screens:**
- **CLAIMABLE (price axis, 4): E1a, E1f, E1g (auction-AVOIDANCE framing — robust only vs always-auction), E6a (recency-base-rate + PSY-persistence-latch framing).**
- **CLAIMABLE (WHAT axis): T5a (calibration gate), T5d, T5e.**
- Survive BH but NOT claimable: E3g/E3h (<2% effect floor), E2l/E2p (binding baseline EWMA failed), E8d (n=41 — support for E8a only), E8b/E8a carry the avoidance economics with the fee-0.20 conservative cell quoted beside them.
- All G5 composition rows FAIL: no composed system beats buy-now-100% — consistent with Exp #0 ground truth and honest by construction (no WHEN skill exists in the tested set).

## Spend (final; live `GET /api/v1/me` this task)

- Balance **7,138c (EUR 71.38)**; headroom above the 3,000c hard floor: 4,138c. **Iteration-3 spend: 0c** (harvest/scoring/skeptic/report all free GETs or local).
- **Night total: 1,585c (EUR 15.85)** by balance delta 8,723 → 7,138 (pilot A 411c + batch-2 settles 393+387+392c + 2c metering rounding). Battery-attributable: 1,583c.
- No further submissions; the Sybilion axis is closed for tonight (12-month API recency wall makes historical-origin audits structurally impossible; any future audit must be prospective).

## Iteration-3 net

The composition round closed the loop: the strongest surviving claim (auction avoidance) survives REAL carry data and translates to window level without worsening CVaR95; the WHAT axis gained a calibrated, deterministic-arithmetic deficit-band recipe; the composed G5(a) gate fails exactly as an honest no-alpha stack must; and the final skeptic pass reproduced every registered number from fresh code. Full production stack: **rw_drift_log + split-conformal bands · EWMA(0.94) vol · roll20 auction-avoidance WHERE rule · recency/PSY RED-latch WHEN gate · EUTL deficit arithmetic + empirical-ratio bands → CVaR optimizer — zero external forecast dependency.** See `MORNING_REPORT.md` (repo root) for the founder-facing page.
