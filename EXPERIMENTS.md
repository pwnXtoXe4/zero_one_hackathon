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
