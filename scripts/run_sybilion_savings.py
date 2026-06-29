"""Sybilion-DRIVEN savings backtest: feed the REAL Sybilion forecasts (already
fetched into data/prepared/sybilion_live_accuracy.json) into the decision engine
and measure realized procurement cost vs the baselines. This replaces the
naive/oracle bracket with one evidence-based savings figure.

No new Sybilion calls — reuses the p10/p50/p90 the live accuracy test fetched.
Usage:  python scripts/run_sybilion_savings.py
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from carbonedge.sybilion_client import ForecastResult
from carbonedge.decision_agent import run_decision_agent
from carbonedge.mac_curve import build_mac_curve
from carbonedge.config import COMPANY_PROFILE
from carbonedge.backtest import _build_regime_monitor, _seed_driver_monitor, _realized_cost_for_plan
from carbonedge.forecast_baselines import (
    baseline_cost_spot, baseline_cost_equal_thirds,
    baseline_cost_random_walk, baseline_cost_mean_reversion,
    baseline_cost_always_horizon_6,
)

ALLOW = 1_000_000           # representative tonnage; %-savings are volume-independent
HORIZONS = [1, 3, 6]

prices = json.loads((REPO / "eu_ets_monthly_prices.json").read_text())
sorted_dates = sorted(prices)
acc = json.loads((REPO / "data" / "prepared" / "sybilion_live_accuracy.json").read_text())

try:
    from carbonedge.fundamental.cap_schedule import build_cap_schedule
    from carbonedge.fundamental.data_sources import load_ets_csv
    from carbonedge.fundamental.balance_model import FundamentalModel
    _ed = load_ets_csv()
    FUND = FundamentalModel(cap_schedule=build_cap_schedule(), emissions_data=_ed) if getattr(_ed, "verified_emissions", None) else None
except Exception:
    FUND = None

per_cutoff = []
for cutoff, cd in sorted(acc.get("per_cutoff", {}).items()):
    rows = {r["horizon"]: r for r in cd["rows"] if r.get("realized") is not None}
    if not all(h in rows for h in HORIZONS):
        print(f"skip {cutoff}: missing realized for {HORIZONS}")
        continue
    last_price = float(cd["last_price"])
    if cutoff not in sorted_dates:
        print(f"skip {cutoff}: not in price series"); continue
    idx = sorted_dates.index(cutoff)
    hist = [prices[d] for d in sorted_dates[:idx + 1]]

    fr = ForecastResult(target_name=f"sybilion_{cutoff}")
    fr.current_value = last_price
    realized_by_h = {}
    for h, r in rows.items():
        fr.forecast_points[h] = {"value": float(r["p50"]), "low": float(r["p10"]), "high": float(r["p90"])}
        realized_by_h[h] = float(r["realized"])

    rm = _build_regime_monitor(hist)
    dm = _seed_driver_monitor({d: prices[d] for d in sorted_dates[:idx + 1]}, sorted_dates[:idx + 1])
    dec = run_decision_agent(
        ets_forecast=fr, mac_curve=build_mac_curve(current_ets_price=last_price),
        budget=COMPANY_PROFILE["annual_reduction_budget_eur"], current_ets_price=last_price,
        allowances_needed=ALLOW, regime_monitor=rm, historical_prices=hist,
        fundamental_model=FUND, driver_monitor=dm, evaluation_date=cutoff,
    )
    plan = dec.procurement
    agent = _realized_cost_for_plan(plan, last_price, realized_by_h)
    spot = baseline_cost_spot(last_price, ALLOW)
    dca = baseline_cost_equal_thirds(realized_by_h, ALLOW, horizons=HORIZONS)
    rw = baseline_cost_random_walk(hist, last_price, realized_by_h, ALLOW, HORIZONS)
    mr = baseline_cost_mean_reversion(hist, last_price, realized_by_h, ALLOW, HORIZONS)
    a6 = baseline_cost_always_horizon_6(realized_by_h, ALLOW)
    per_cutoff.append({
        "cutoff": cutoff, "strategy": plan.strategy, "last_price": last_price,
        "agent": agent, "spot": spot, "dca": dca, "rw": rw, "mr": mr, "a6": a6,
        "pct_vs_spot": (spot - agent) / spot, "pct_vs_dca": (dca - agent) / dca if dca else None,
    })

if not per_cutoff:
    print("No complete cutoffs yet."); sys.exit(0)

def pooled(key):
    ta = sum(c["agent"] for c in per_cutoff)
    tb = sum(c[key] for c in per_cutoff if c[key] is not None)
    return (tb - ta) / tb if tb else 0.0

pooled_spot = pooled("spot")
pooled_dca = pooled("dca")
cur = prices[sorted_dates[-1]]

companies = json.loads((REPO / "data" / "mock" / "companies.json").read_text())
per_company = []
for c in companies:
    deficit = c["forecast_emissions"] - (c["free_allocation"] + c["current_allowances"])
    if deficit <= 0:
        per_company.append({"id": c["id"], "deficit": deficit, "note": "LONG"}); continue
    spend = deficit * cur
    per_company.append({
        "id": c["id"], "deficit": deficit, "annual_spend_eur": round(spend),
        "savings_vs_spot_eur": round(pooled_spot * spend),
        "savings_vs_dca_eur": round(pooled_dca * spend),
    })

out = {
    "n_cutoffs": len(per_cutoff), "current_price": cur,
    "pooled_pct_vs_spot": pooled_spot, "pooled_pct_vs_dca": pooled_dca,
    "per_cutoff": per_cutoff, "per_company": per_company,
}
print("\n=== SYBILION-DRIVEN SAVINGS ===")
for c in per_cutoff:
    print(f"  {c['cutoff']}: {c['strategy']:<10} vs_spot={c['pct_vs_spot']*100:+.2f}% vs_dca={(c['pct_vs_dca'] or 0)*100:+.2f}%")
print(f"  POOLED vs spot: {pooled_spot*100:+.2f}% | vs DCA: {pooled_dca*100:+.2f}%")
(REPO / "data" / "prepared" / "sybilion_savings.json").write_text(json.dumps(out, indent=2))
print("RESULTS_JSON:" + json.dumps(out))
