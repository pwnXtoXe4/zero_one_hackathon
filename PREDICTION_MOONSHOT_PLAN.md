# PREDICTION MOONSHOT — Overnight Autonomous Loop Plan

> **Handoff document.** Give this file to an orchestrator agent (Claude Code session with Workflow/Agent tools, run overnight). It spawns many sub-agents per iteration, works in a loop, and stops only on the stop conditions in §7.
>
> Companion file: `RESEARCH_INPUTS.md` (generated 2026-06-30 by 5 research scouts — prioritized experiments, data URLs, gate definitions). Read it FIRST; it overrides the generic defaults below where more specific.

---

## 0. Mission & honest ground truth

**Mission:** Build our OWN prediction capability (replacing the Sybilion API) that tells an EU-ETS-obligated company **WHAT volume to buy, WHEN to buy, and WHERE to buy** (EEX primary auction vs secondary/OTC) — and **prove or definitively refute** each piece with hard statistics.

**Ground truth this plan must respect (validated 2026-06-29/30, see `REPORT.md` + `scripts/run_robust_validation.py` on branch `hardening-prototype`):**
- Monthly EUA price *level* ≈ random walk on 134 monthly points; "buy everything now" beat every timing strategy on cost AND risk. Diebold-Mariano confirmed.
- 91% of the Climate-TRACE emissions panel is synthetic; genuinely variable plants ≈ random walk.
- Therefore: **the loop does not get to "believe" — every claimed win passes the gates in §4, including multiple-testing correction, or it is logged as a failure.**

**The intellectual move that makes success possible:** decompose "prediction" into targets that are *not* the (probably efficient) price level:

| ID | Target | Question it answers | Prior (from evidence) |
|----|--------|--------------------|----------------------|
| T1 | Price returns / direction (daily + monthly) | WHEN to buy | Likely FAIL — test first with best data/models, kill fast |
| T2 | Price **volatility** (GARCH/HAR family) | HOW to size tranches / CVaR input | Likely PASS — vol is the classic predictable quantity |
| T3 | **Regime / bubble** detection (PSY etc., already 8 correct FREEZE events) | WHEN to pause buying | Partially proven in our own backtest |
| T4 | **Auction-vs-spot spread** (EEX clearing vs same-day secondary; cover ratio) | WHERE to buy | Open — the most promising unexplored axis |
| T5 | Deficit **bands** per company (deterministic schedule + uncertainty band, real EUTL data) | WHAT volume | Deterministic core is law; band calibration is testable |
| T6 | **Decision quality without alpha** (CVaR execution vs naive, given T2–T5 inputs) | the product | Architecture already proven sound via oracle backtest |

"WHAT/WHEN/WHERE" = T5 (what) + T2/T3 (when-shape, risk-aware) + T4 (where) + T6 (composition). T1 is the moonshot bet; it gets a fair, data-upgraded shot but a strict kill rule.

---

## 1. Non-negotiable rules for the orchestrator

1. **Never trust a sub-agent's success claim.** Every "gate passed" result is re-run by an independent **Skeptic agent** (fresh context) that checks: look-ahead leakage, target leakage in features, off-by-one alignment, train/test contamination, seed-hacking, and re-executes the eval script itself. Only Skeptic-confirmed results count.
2. **Log everything to `EXPERIMENTS.md`** (append-only): hypothesis, data, model, config, metrics, gate results, verdict (PASS/FAIL/INCONCLUSIVE), wall-time, next action. This file is the product of the night even if everything fails.
3. **Baselines first.** No model result means anything until the naive baselines (random walk, seasonal naive, historical-vol, discount=0) are computed on the *same* splits.
4. **Budgets:** Sybilion may burn **€50–70 of the €100 balance** (owner-approved) on a real benchmark battery — it must be *definitively* judged, not spared. Check spend via `GET https://sybilion.dev/api/v1/me` (Bearer token from `.env`); **hard stop at balance < €30**. No paid data. CPU-sized models only (Chronos-Bolt small/base, TimesFM 200M, NHITS/TFT/PatchTST, LightGBM, arch/GARCH). Fine-tuning only on models with a documented CPU/small-GPU recipe (LoRA only, never full FT).
5. **Commit checkpoints:** after each completed iteration, `git add` new scripts/artifacts + commit on branch `prediction-moonshot` (never on main). Never commit data files >10 MB or secrets.
6. **Windows environment:** Python 3.13, repo root `C:/Users/masho/Documents/TU/Sachen/ZeroOneHackaton/zero_one_hackathon`. Set `PYTHONIOENCODING=utf-8`. Use the venv-less global python (deps already installed) + `pip install` what's missing.
7. **REAL DATA ONLY (owner directive):** no experiment may train or evaluate on mock/synthetic inputs. Banned: `data/mock/*`, the synthetic 91% of the Climate-TRACE panel, `frontend/src/data/mock.ts`-derived numbers, and any generated placeholder series. Allowed: EEX auction results, exchange/market daily prices (ICE/Yahoo/FRED/ECB/Ember), EUTL verified emissions, Eurostat. Every dataset gets a provenance line in `EXPERIMENTS.md`; an experiment on unverified data is auto-FAIL.
8. **Research → Execute → Evaluate, every step:** before any non-trivial step (a data source, a model choice, a fine-tune), spawn a short research sub-agent that answers "does this make sense, why, and what does the literature/doc say" (≤15 min). Then execute. Then an evaluate sub-agent scores the result against the gates and writes the lesson to `EXPERIMENTS.md` (what worked, what to change). No step skips this cycle; failures produce a lesson, not silence.
9. **Sybilion-first decision gate:** Phase 0b (below) judges Sybilion on a live walk-forward battery. If Sybilion passes G2 vs naive baselines on CRPS/pinball → it stays a component and the night focuses on the decision layers. If it fails → it is dropped and the night's compute goes to zero-shot + fine-tuned open-source models. Either way the answer is *evidence*, not vibes.

---

## 2. Phase 0 — Harness & baselines (first ~1h, sequential, do this before any modeling)

1. `git fetch && git checkout -b prediction-moonshot origin/main` (merge `origin/hardening-prototype` INTO the branch — it has the validation harness: `scripts/run_robust_validation.py`, `run_savings_backtest.py`, `run_sybilion_savings.py`, `run_emissions_forecast_test.py`, plus `pyproject.toml` and tests. Resolve conflicts in favor of hardening.)
2. Run the existing test suite + `run_robust_validation.py` once to reproduce the published baseline numbers. Record in `EXPERIMENTS.md` as Experiment #0. If it doesn't reproduce, fix the harness first — nothing else matters until it does.
3. Build `moonshot/eval.py` — ONE shared evaluation module every experiment must import: walk-forward splitter (purged, embargoed), DM test w/ HAC, CRPS + pinball, MASE vs seasonal naive, and the multiple-testing ledger (§4 G4). No experiment may hand-roll its own eval.
4. **Phase 0b — Sybilion benchmark BATTERY (budget €50–70, the "is Sybilion good enough" verdict):**
   - Design: live walk-forward by **series truncation** — submit the monthly EUA series cut off at N historical origins (e.g. 12–24 origins spread over 2021–2025, h=6) via async jobs (parallelize; each job ~15 min, so batch submissions). Same protocol for 2–3 REAL emissions series (EUTL/genuinely-variable plants) if budget allows.
   - Per origin: store full quantile response; score CRPS/pinball + MASE vs (a) random-walk-with-drift bands, (b) seasonal naive, (c) GARCH-band RW. DM test across origins.
   - Track spend after every batch (`/api/v1/me`); stop at balance < €30.
   - **Verdict (rule 9):** PASS → Sybilion remains the band-forecaster component; FAIL → dropped, open-source track takes over. Either way, log Experiment #1 with the full table.

## 3. Phase 1 — Data upgrade (parallel fan-out, ~5–8 agents)

The single biggest lever: our refutation used **134 monthly points**. Daily data gives ~2,800+; auction data adds a new target entirely. Per `RESEARCH_INPUTS.md` data list, spawn one agent per source, each producing `data/moonshot/<source>.parquet` + a provenance note in `EXPERIMENTS.md`:

- D1: Daily EUA settlement prices, max history (we already have `data/raw/carbon_emission_futures_data.csv`, 2849 rows — validate & extend).
- D2: **EEX auction results** per auction: clearing price, cover ratio, volume (target for T4). Scrape/download the EEX result archive.
- D3: Daily exogenous drivers: TTF gas, API2 coal, German baseload power, Brent, EURUSD, ECB rates.
- D4: **EUTL** verified emissions + free allocation per installation (the *real* compliance panel → replaces synthetic Climate-TRACE for T5).
- D5 (optional): positioning/COT-style reports, options IV if freely accessible.

Each data agent must write a validation cell: row count, date range, NaN%, and an alignment check against a known price point. Bad data is worse than no data.

## 4. The gates (an experiment "works" only if ALL its gates pass)

- **G1 — Statistical skill:** beats its naive baseline out-of-sample: DM test p<0.05 (HAC) for point/cost metrics; CRPS improvement for probabilistic targets; MASE<1 vs seasonal naive where applicable.
- **G2 — Walk-forward only:** purged/embargoed walk-forward; no random shuffles; features known at decision time (T-1 close for daily decisions).
- **G3 — Skeptic replication:** independent agent re-runs from scratch and hunts leakage. Unreplicated = failed.
- **G4 — Multiple-testing control:** the orchestrator keeps a ledger of EVERY hypothesis tested (incl. failures); final claims must survive Benjamini-Hochberg at q=0.10 across the whole night (or White's Reality Check on the strategy family). This is the rule that keeps the loop honest at 3 a.m.
- **G5 — Economic gate (for anything feeding WHEN/WHERE):** plugged into the procurement backtest (`src/backtest_e2e.py` / `scripts/run_savings_backtest.py`), it must beat **buy-all-now** on realized cost AND not worsen CVaR₉₅, over the full walk-forward, after ~€0.05/t transaction cost. (For T4: beat "always secondary at spot"; for T2: improve CVaR of the plan at equal cost.)

**Kill criteria:** T1 daily/monthly direction — if after the top-3 prioritized model×data configs from `RESEARCH_INPUTS.md` no G1 pass, T1 is declared dead for the night (log it, move the compute to T2/T4). Any experiment >90 min wall-time without a metric = auto-kill and log.

## 5. Phase 2 — The experiment loop (the whole night)

Maintain a **priority queue** of experiment specs, seeded from `RESEARCH_INPUTS.md` §1 (shortlist), then extended dynamically. Iterate:

```
while queue not empty AND stop conditions not met:
    batch = pop top 3–5 experiments (independent → run as parallel sub-agents)
    for each: implement in moonshot/experiments/expNNN_<slug>.py (imports moonshot/eval.py)
    run → metrics → gates G1/G2
    if G1&G2 pass → spawn Skeptic agent (G3) → if confirmed, add to candidates ledger (G4 pending)
    append EXPERIMENTS.md; commit
    re-prioritize queue:
      - a PASS spawns follow-ups (more features, other horizon, ensemble with other passes)
      - a FAIL spawns at most ONE informed variant, then that line dies
    every 3 iterations: run a Synthesis agent that re-reads EXPERIMENTS.md and prunes/reorders the queue
```

Seed queue (superseded by `RESEARCH_INPUTS.md` where it conflicts):
1. **T4-a:** Predict EEX auction discount (clearing − same-day spot) with LightGBM on {cover-ratio history, auction size, weekday, MSR-period, gas/coal moves}; baseline: discount=0. Economic form: "bid at auction only when predicted discount>fee" vs always-spot. (G5 applies.)
2. **T2-a:** GARCH(1,1)/EGARCH + HAR-RV on daily EUA returns → 1–20d vol forecast; baseline: rolling historical vol. Feed into CVaR sizing (G5: risk improvement at equal cost).
3. **T1-a:** Chronos-Bolt (zero-shot) + Chronos-2 (with gas/coal/power covariates) on daily EUA, horizons 1/5/20d, CRPS + direction vs RW.
4. **T1-b:** LightGBM direction classifier on daily features (momentum, carry, gas-coal switching spread, auction-supply calendar, seasonality) — the "everything a practitioner would try" shot.
5. **T1-c (only if T1-a or T1-b shows a pulse):** fine-tune Chronos-Bolt-small on daily EUA + covariates per recipe in `RESEARCH_INPUTS.md`.
6. **T5-a:** EUTL-based deficit bands: deterministic free-allocation phase-out (extend `carbonedge/fundamental/cap_schedule.py` with the 2026→2034 table) × emissions uncertainty band from each installation's own history; gate: band coverage (90% band covers ~90% of actuals) on held-out years.
7. **T3-a:** Re-validate PSY bubble/regime detector on daily data; measure FREEZE-value in the backtest (already partially proven).
8. **T2/T3/T4 ensemble → T6:** wire every PASSED component into the CVaR optimizer (`carbonedge/procurement/optimizer.py`) — replace Sybilion inputs with our own vol/regime/spread signals + flat price median. Full `backtest_e2e` walk-forward. **This is the finish line: G5 on the composed system.**

## 6. Phase 3 — Integration (only for gate-passing components)

- Build `src/engine/forecasters/own_model.py` exposing the same interface the pipeline expects (quantiles p05–p95 + backtest metrics), so it is a drop-in for `sybilion_client`/`decision_adapter`.
- Side-by-side artifact: our model vs Sybilion benchmark shot (Phase 0) vs naive — one table, one chart.
- If T4 passed: add a "WHERE" recommendation (auction vs secondary + expected discount) to the decision payload; surface in the StoryPage plan card.

## 7. Stop conditions & morning report

**Stop when:** (a) T6 composed system passes G5 (Skeptic-confirmed) → SUCCESS; or (b) queue exhausted incl. informed variants → EVIDENCE-COMPLETE; or (c) 07:30 local time; or (d) budget exhausted. Whichever first.

**Morning report (`MORNING_REPORT.md`, also the final chat message):**
1. Verdict per target T1–T6: PASS / FAIL / INCONCLUSIVE, with the key number and the gate that decided it.
2. The candidates ledger after G4 correction (what survives multiple testing — expect fewer than passed G1!).
3. If SUCCESS: what the composed system saves vs buy-all-now (cost + CVaR), and exactly which components carry it.
4. If mostly FAIL: the definitive evidence write-up ("we tried X model classes × Y data upgrades; here is why the WHEN-axis is dead and what survives on WHERE/RISK/WHAT") — this is *also* a valuable outcome: it ends the debate with receipts.
5. Every artifact path + how to re-run.

---

## 8. Orchestration topology (per iteration)

- 1 **Orchestrator** (this plan) — owns queue, ledger, budget, commits.
- 3–5 **Experiment agents** in parallel (implement + run one spec each; `isolation: worktree` if they touch shared files).
- 1 **Skeptic** per G1-pass (fresh context, adversarial).
- 1 **Synthesis** agent every ~3 iterations (prune queue, spot patterns).
- Data agents (Phase 1) run once up front, re-spawned only on data bugs.

Sub-agent prompts must include: repo path, the shared-eval import rule (§2.3), the gate definitions verbatim (§4), the no-trust rule (§1.1), and the EXPERIMENTS.md append format.

## 9. Launch instruction

Start the loop with:
> Read `PREDICTION_MOONSHOT_PLAN.md` and `RESEARCH_INPUTS.md` in the repo root. Execute the plan exactly: Phase 0 first, then Phase 1 fan-out, then the Phase 2 loop with parallel experiment agents, Skeptic verification, and the G1–G5 gates. Work autonomously all night on branch `prediction-moonshot`; self-pace with ScheduleWakeup between long-running steps; stop on §7 conditions and write `MORNING_REPORT.md`.

*Prepared 2026-06-30. Honest premise: the loop either finds real, gate-surviving predictability (most likely on volatility, regimes, auction-spread, deficit bands — the components that compose into WHAT/WHEN/WHERE) or produces the definitive, multiple-testing-corrected evidence that the WHEN-axis cannot be beaten. Both outcomes are worth the night.*
