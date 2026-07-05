"""G5-A plan dump — run the HARDENING engine (worktree @5d87b56) walk-forward
and serialize every procurement plan for the moonshot venue-execution harness.

Config mirrors scripts/run_savings_backtest.py (naive, seed 42, asymptotic PSY,
n_paths=4000 via the same optimizer patch) but with step_months=1 and
start_date=2022-07-01 so eval windows cover the registered E1 OOS era.

Output: plans JSON with, per window: eval_date, spot_price, strategy,
allowances_needed, uncovered_tons, and [(label, horizon, tons), ...].

Run:  python dump_plans_g5a.py  (from the hardening worktree root)
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from carbonedge.backtest import run_backtest  # noqa: E402
import carbonedge.decision_agent as _da  # noqa: E402
from carbonedge.procurement.optimizer import optimize_procurement as _opt  # noqa: E402

N_PATHS = 4000
OUT = Path(r"C:/Users/masho/Documents/TU/Sachen/ZeroOneHackaton/zero_one_hackathon/moonshot/experiments/exp008_hardening_plans.json")


def _fast_opt(*a, **k):
    k.setdefault("n_paths", N_PATHS)
    return _opt(*a, **k)


_da.optimize_procurement = _fast_opt

prices = json.loads((REPO / "eu_ets_monthly_prices.json").read_text())

bt = run_backtest(
    prices,
    forecast_mode="naive",
    warmup_months=48,
    step_months=1,
    min_windows=6,
    seed=42,
    use_asymptotic_psy=True,
    allowances_needed=1_000_000,
    start_date="2022-07-01",
)

plans = []
for w in bt.windows:
    # trace.allocation carries {"SPOT": tons, "h1": tons, "h3": ..., "h6": ...}
    # exactly as _realized_cost_for_plan prices them (SPOT at eval month,
    # h at eval+h). Cross-check totals against windows_detail.
    alloc = dict(w.trace.allocation) if w.trace else {}
    detail_total = sum(int(d["tons"]) for d in (w.windows_detail or []))
    alloc_total = sum(int(v) for v in alloc.values())
    if alloc_total != detail_total:
        raise AssertionError(
            f"{w.evaluation_date}: trace allocation {alloc_total} != "
            f"windows_detail {detail_total}")
    uncovered = max(0, int(w.allowances_needed) - alloc_total)
    plans.append({
        "eval_date": w.evaluation_date,
        "spot_price": w.spot_price,
        "strategy": w.procurement_strategy,
        "allowances_needed": int(w.allowances_needed),
        "allocation": {k: int(v) for k, v in alloc.items()},
        "uncovered_tons": uncovered,
        "realized_cost_agent_monthlyjson": w.realized_cost_agent,
        "realized_cost_spot_monthlyjson": w.realized_cost_spot,
    })

out = {
    "engine": "hardening worktree origin/hardening-prototype @5d87b56",
    "config": {
        "forecast_mode": "naive", "warmup_months": 48, "step_months": 1,
        "min_windows": 6, "seed": 42, "use_asymptotic_psy": True,
        "allowances_needed": 1_000_000, "n_paths": N_PATHS,
        "start_date": "2022-07-01",
        "prices_file": "eu_ets_monthly_prices.json (134 months, validated Exp #0)",
    },
    "n_windows": len(plans),
    "plans": plans,
}
OUT.write_text(json.dumps(out, indent=2))
print(f"wrote {OUT} ({len(plans)} windows)")
