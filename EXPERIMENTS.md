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

---

## Infra F2 — shared eval module          [status: DONE]
`moonshot/eval.py` (+ `moonshot/__init__.py`, tests in `moonshot/test_eval.py`, 48 tests green via `python -m pytest moonshot/test_eval.py -q`). No hypothesis tested — no ledger row.
- **Splitters:** expanding-window walk-forward with purge/embargo = h. `daily_splits(n, h)` (min_train=1000, step=5, h∈{1,5,21}), `monthly_splits(n, h)` (min_train=60, step=1, h∈{1,3,6}). Each fold exposes `origin` (last obs known at decision time), `test_index = origin + h`, and `supervised_feature_end = origin − h` (embargoed feature-origin bound for label construction inside train). Folds self-validate via leakage checks at generation time.
- **Metrics** (all smaller-is-better, pointwise output available for DM): `pinball_loss` (matches `utilsforecast.losses.quantile_loss`, cross-checked in tests), `crps_quantile` (quantile-average approx = 2×`mqloss`, converges to analytic Gaussian CRPS within 2e-3 at 199 quantiles), `mase`/`mase_scale` vs seasonal naive (Hyndman-Koehler in-sample scale), `qlike` (Patton 2011 non-negative form, r/f − ln(r/f) − 1), `empirical_coverage` + `band_coverage` for 80% (q10–q90) / 90% (q05–q95) bands.
- **Inference:** `diebold_mariano(loss_a, loss_b, horizon, alternative)` — Newey-West Bartlett HAC with truncation lag h−1 (overridable), Harvey-Leybourne-Newbold small-sample correction with Student-t(T−1) p-values, one-sided alternatives for G3 (`"less"` = model a better). Verified against hand-computed statistics (DM=4.47214→HLN 3.87298, t₃ p=0.03047 on d=[1,2,3,4]). `benjamini_hochberg(pvals, q=0.10)` step-up FDR for the G4 ledger — order-invariant, NaN counts toward m but never rejects, reproduces the BH-1995 Section-5 example (4/15 rejections at q=0.05).
- **Leakage guards:** `assert_features_at_origin`, `assert_no_test_leakage` (h-step embargo), `validate_split`; all raise `LeakageError`. Datetime and integer indices supported.
- Usage rule for tonight: every experiment E1–E7 evaluates through this module; DM runs on pointwise loss series from identical splits; every raw p-value (incl. failures) goes into the G4 table above and through `benjamini_hochberg` at the end.
