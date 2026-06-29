"""Run the CarbonEdge procurement backtest on the real EUA price history and
translate the result into per-company euro savings.

Usage:  python scripts/run_savings_backtest.py [naive|oracle]

- naive  = honest out-of-sample forecast (random-walk-with-drift, no leakage)
- oracle = actual-future + noise (upper bound; NOT evidence of skill)

Prints the full backtest report, then a machine-readable RESULTS_JSON block.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from carbonedge.backtest import run_backtest, format_backtest_report  # noqa: E402
import carbonedge.decision_agent as _da  # noqa: E402
from carbonedge.procurement.optimizer import optimize_procurement as _opt  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "naive"
STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 3        # months between eval windows
N_PATHS = int(sys.argv[3]) if len(sys.argv) > 3 else 4000  # Monte-Carlo paths (prod=10k)
PRICES_FILE = REPO / "eu_ets_monthly_prices.json"   # 134 months, 2015-04 .. 2026-05
REPRESENTATIVE_TONS = 1_000_000                      # %-savings are volume-independent


# Speed knob: a backtest issues thousands of optimizer calls. Inject a smaller
# Monte-Carlo path count (production default is 10k) WITHOUT editing engine
# source — the CVaR allocation is stable well below 10k paths.
def _fast_opt(*a, **k):
    k.setdefault("n_paths", N_PATHS)
    return _opt(*a, **k)


_da.optimize_procurement = _fast_opt


def _pct_and_totals(windows, attr_base):
    """Aggregate agent vs one baseline: total agent cost, total baseline cost,
    pooled % savings (1 - sum(agent)/sum(base)), and per-window mean %."""
    pairs = [(w.realized_cost_agent, getattr(w, attr_base)) for w in windows
             if getattr(w, attr_base) is not None]
    if not pairs:
        return None
    ta = sum(a for a, _ in pairs)
    tb = sum(b for _, b in pairs)
    pooled_pct = (tb - ta) / tb if tb else 0.0
    per_window = [ (b - a) / b for a, b in pairs if b ]
    mean_pct = sum(per_window) / len(per_window) if per_window else 0.0
    return {"n": len(pairs), "total_agent": ta, "total_base": tb,
            "pooled_pct": pooled_pct, "mean_window_pct": mean_pct}


def main():
    prices = json.loads(PRICES_FILE.read_text())
    bt = run_backtest(
        prices,
        forecast_mode=MODE,
        warmup_months=48,
        step_months=STEP,
        min_windows=6,
        seed=42,
        use_asymptotic_psy=True,          # fast; PSY is approximate but adequate here
        allowances_needed=REPRESENTATIVE_TONS,
    )

    print(format_backtest_report(bt, prices))

    windows = bt.windows
    mean_spot = sum(w.spot_price for w in windows) / len(windows) if windows else 0.0

    baselines = {
        "buy_all_at_spot": "realized_cost_spot",
        "equal_thirds_dca": "realized_cost_equal_thirds",
        "random_walk": "realized_cost_random_walk",
        "mean_reversion": "realized_cost_mean_reversion",
        "always_horizon_6": "realized_cost_always_6",
    }
    base_summ = {}
    for name, attr in baselines.items():
        s = _pct_and_totals(windows, attr)
        if s:
            base_summ[name] = s

    # DM significance from the backtest's own stats objects
    def _dm(stats):
        if stats is None:
            return None
        return {"mean_savings": stats.mean_savings, "dm_statistic": stats.dm_statistic,
                "dm_p_value": stats.dm_p_value, "dm_significant": bool(stats.dm_significant)}
    dm = {
        "buy_all_at_spot": _dm(bt.stats_vs_spot),
        "equal_thirds_dca": _dm(bt.stats_vs_equal_thirds),
        "random_walk": _dm(bt.stats_vs_random_walk),
        "mean_reversion": _dm(bt.stats_vs_mean_reversion),
        "always_horizon_6": _dm(bt.stats_vs_always_6),
    }

    # Per-company euro savings: %savings x (annual deficit x mean spot price).
    companies = json.loads((REPO / "data" / "mock" / "companies.json").read_text())
    pct_spot = base_summ.get("buy_all_at_spot", {}).get("pooled_pct", 0.0)
    pct_dca = base_summ.get("equal_thirds_dca", {}).get("pooled_pct", 0.0)
    per_company = []
    for c in companies:
        avail = c["free_allocation"] + c["current_allowances"]
        deficit = c["forecast_emissions"] - avail
        if deficit <= 0:
            per_company.append({"id": c["id"], "sector": c.get("sector"),
                                "deficit": deficit, "note": "LONG (surplus) — no procurement"})
            continue
        annual_spend = deficit * mean_spot
        per_company.append({
            "id": c["id"], "sector": c.get("sector"), "deficit": deficit,
            "annual_spend_eur_at_spot": round(annual_spend),
            "savings_vs_buy_all_now_eur": round(pct_spot * annual_spend),
            "savings_vs_dca_eur": round(pct_dca * annual_spend),
        })

    results = {
        "mode": MODE,
        "period": f"{sorted(prices)[0]} .. {sorted(prices)[-1]}",
        "n_windows": bt.total_windows,
        "win_rate_vs_spot": bt.win_rate,
        "mean_spot_price": round(mean_spot, 2),
        "strategy_counts": bt.strategy_counts,
        "regime_breakdown": bt.regime_breakdown,
        "baseline_savings": base_summ,
        "dm_significance": dm,
        "per_company": per_company,
    }
    out = REPO / "data" / "prepared" / f"savings_backtest_{MODE}.json"
    out.write_text(json.dumps(results, indent=2))
    print("\nRESULTS_JSON:" + json.dumps(results))
    print(f"\nSaved -> {out}")


if __name__ == "__main__":
    main()
