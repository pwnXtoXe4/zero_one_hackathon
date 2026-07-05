"""
CarbonEdge — Purchase-Timing Backtest (story page artifact generator)
=====================================================================

Question answered: "Does spreading the EUA purchase over the year beat
waiting until the compliance deadline?"

This is a DEFENSIBLE, HONEST backtest:

  * 100% historical REALIZED prices (data/raw/eua_prices_monthly.json,
    badged real in the data audit). NO forecasts. NO synthetic data.
    No Sybilion model output is used anywhere — that is the whole point
    of its credibility.
  * Every full calendar year is reported (2021-2025), including the years
    where the ladder LOST. Win-rate and ranges are mandatory; never a
    single cherry-picked "you save EUR X" number.
  * Conservative assumptions (zero transaction cost, zero cost of capital)
    both lean AGAINST the ladder, so the reported result is a floor.
  * A "buy everything in January" control baseline is included so a reader
    can see whether the ladder's apparent edge comes from laddering skill
    or merely from being long carbon earlier in a rising market.

The headline is RISK REDUCTION (avoiding a bad single-shot buy), NOT
guaranteed savings — because the data does not support a savings guarantee.

Run:
    python scripts/story_backtest.py
Writes:
    data/prepared/story_backtest.json

Self-check (fresh process): the 2023 showcase must report
    ladder_avg_price == 84.55  and  eur_avoided_vs_worst == 2_133_100.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

# ── Paths (repo-root relative; this file lives in scripts/) ──────────────
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRICE_SERIES = PROJECT_ROOT / "data" / "raw" / "eua_prices_monthly.json"
CROSS_CHECK = PROJECT_ROOT / "data" / "prepared" / "carbon_futures_monthly_mean.json"
OUTPUT = PROJECT_ROOT / "data" / "prepared" / "story_backtest.json"

# ── Fixed, pre-committed parameters (NOT tuned to outcomes) ──────────────
DEFICIT_TONS = 166_000          # net certificate shortfall for one compliance year
LADDER_TRANCHES = 12            # one equal tranche per calendar month
FULL_YEAR_MONTHS = 12

SCHEMA_VERSION = "1.0"

# ── Caveat text (verbatim, surfaced by the frontend) ─────────────────────
HONESTY_NOTE = (
    "Historical realized prices only — no forecasts, no synthetic data. "
    "Laddering is NOT a guaranteed saving: it reduces timing regret. "
    "Results depend on the year. EUR figures scale linearly with deficit_tons "
    "and exclude transaction costs and cost of capital."
)

CAVEAT_SHORT = (
    "Illustrative, not a forecast. Based on actual EU-ETS monthly prices, "
    "2021-2025 (5 years, monthly data). Spreading purchases was cheaper than "
    "deadline-buying in 3 of 5 years and more expensive in 2 (when prices "
    "fell). Year-by-year outcomes ranged from about -7% to +31%. Most of the "
    "average benefit comes from one exceptional year (2021). Past price "
    "patterns do not predict future prices. Figures exclude transaction and "
    "financing costs. This is not investment advice."
)

CAVEAT_METHOD = (
    "We compared a fixed, pre-defined strategy of buying equal amounts each "
    "month against buying the full volume at the December deadline, using "
    "historical EU-ETS allowance prices. We did not optimise the strategy "
    "against the outcomes, and we did not use any forecast — this measures the "
    "effect of timing alone, not of our model's predictions. Because the "
    "strategy buys earlier on average, it tends to win when carbon prices rise "
    "and lose when they fall; the result is therefore partly a reflection of "
    "the market's direction over this period, not a guaranteed edge. We show "
    "every year, including losses. Your actual results will differ."
)


def _load(path: Path) -> dict[str, float]:
    with open(path, encoding="utf-8") as f:
        return {k: float(v) for k, v in json.load(f).items()}


def _group_full_years(prices: dict[str, float]) -> dict[int, dict[int, float]]:
    """Group {YYYY-MM-DD: price} into {year: {month: price}}."""
    by_year: dict[int, dict[int, float]] = defaultdict(dict)
    for date_str, price in prices.items():
        year, month, _ = date_str.split("-")
        by_year[int(year)][int(month)] = price
    return by_year


def _month_label(year: int, month: int) -> str:
    return f"{year}-{month:02d}"


def _round2(x: float) -> float:
    return round(x, 2)


def compute_year(year: int, months: dict[int, float]) -> dict | None:
    """Compute all strategy costs for one full calendar year. None if partial."""
    if len(months) < FULL_YEAR_MONTHS:
        return None

    monthly = [months[m] for m in range(1, FULL_YEAR_MONTHS + 1)]

    ladder_avg = mean(monthly)                 # equal monthly tranches
    deadline_price = months[FULL_YEAR_MONTHS]  # December buy
    jan_price = months[1]                       # buy-all-in-January control
    worst_price = max(monthly)
    best_price = min(monthly)
    worst_month = _month_label(year, monthly.index(worst_price) + 1)
    best_month = _month_label(year, monthly.index(best_price) + 1)

    cost_ladder = DEFICIT_TONS * ladder_avg
    cost_deadline = DEFICIT_TONS * deadline_price
    cost_january = DEFICIT_TONS * jan_price
    cost_worst = DEFICIT_TONS * worst_price
    cost_best = DEFICIT_TONS * best_price

    eur_saved_vs_deadline = cost_deadline - cost_ladder
    pct_saved_vs_deadline = eur_saved_vs_deadline / cost_deadline * 100.0

    eur_avoided_vs_worst = cost_worst - cost_ladder        # always >= 0
    pct_avoided_vs_worst = eur_avoided_vs_worst / cost_worst * 100.0

    # Control: how does buying ALL in January compare to the ladder?
    # Positive => ladder cheaper than front-loading; negative => front-loading
    # (being long earlier) beats the ladder. Exposes the directional bet.
    eur_ladder_vs_january = cost_january - cost_ladder
    pct_ladder_vs_january = eur_ladder_vs_january / cost_january * 100.0

    return {
        "year": year,
        "months": FULL_YEAR_MONTHS,
        "ladder_avg_price": _round2(ladder_avg),
        "deadline_price": _round2(deadline_price),
        "january_price": _round2(jan_price),
        "worst_month_price": _round2(worst_price),
        "worst_month": worst_month,
        "best_month_price": _round2(best_price),
        "best_month": best_month,
        "cost_ladder_eur": round(cost_ladder),
        "cost_deadline_eur": round(cost_deadline),
        "cost_january_eur": round(cost_january),
        "cost_worst_eur": round(cost_worst),
        "cost_best_eur": round(cost_best),
        "eur_saved_vs_deadline": round(eur_saved_vs_deadline),
        "pct_saved_vs_deadline": _round2(pct_saved_vs_deadline),
        "eur_avoided_vs_worst": round(eur_avoided_vs_worst),
        "pct_avoided_vs_worst": _round2(pct_avoided_vs_worst),
        "eur_ladder_vs_january": round(eur_ladder_vs_january),
        "pct_ladder_vs_january": _round2(pct_ladder_vs_january),
        "ladder_cheaper_than_deadline": cost_ladder < cost_deadline,
        "ladder_cheaper_than_january": cost_ladder < cost_january,
    }


def build_artifact() -> dict:
    prices = _load(PRICE_SERIES)
    by_year = _group_full_years(prices)

    per_year: list[dict] = []
    excluded: list[str] = []
    for year in sorted(by_year):
        row = compute_year(year, by_year[year])
        if row is None:
            n = len(by_year[year])
            excluded.append(f"{year} (partial, {n} month{'s' if n != 1 else ''})")
        else:
            per_year.append(row)

    full_years = [r["year"] for r in per_year]

    # ── Summary across all full years (ranges + win-rate are mandatory) ──
    pct_dl = [r["pct_saved_vs_deadline"] for r in per_year]
    eur_dl = [r["eur_saved_vs_deadline"] for r in per_year]
    pct_worst = [r["pct_avoided_vs_worst"] for r in per_year]
    pct_jan = [r["pct_ladder_vs_january"] for r in per_year]

    wins_dl = sum(1 for r in per_year if r["ladder_cheaper_than_deadline"])
    losses_dl = len(per_year) - wins_dl
    wins_jan = sum(1 for r in per_year if r["ladder_cheaper_than_january"])

    # Mean excluding 2021 (the Phase-4 launch outlier) — disclosed, not hidden.
    pct_dl_ex2021 = [
        r["pct_saved_vs_deadline"] for r in per_year if r["year"] != 2021
    ]

    summary = {
        "n_full_years": len(per_year),
        "ladder_vs_deadline": {
            "mean_pct": _round2(mean(pct_dl)),
            "min_pct": _round2(min(pct_dl)),
            "max_pct": _round2(max(pct_dl)),
            "mean_pct_excluding_2021": _round2(mean(pct_dl_ex2021)) if pct_dl_ex2021 else None,
            "mean_eur": round(mean(eur_dl)),
            "min_eur": round(min(eur_dl)),
            "max_eur": round(max(eur_dl)),
            "win_rate": round(wins_dl / len(per_year), 2),
            "wins": wins_dl,
            "losses": losses_dl,
        },
        "ladder_vs_worst_month": {
            "mean_pct": _round2(mean(pct_worst)),
            "min_pct": _round2(min(pct_worst)),
            "max_pct": _round2(max(pct_worst)),
            "always_non_negative": all(p >= 0 for p in pct_worst),
        },
        "ladder_vs_january_control": {
            "mean_pct": _round2(mean(pct_jan)),
            "min_pct": _round2(min(pct_jan)),
            "max_pct": _round2(max(pct_jan)),
            "ladder_beats_january_count": wins_jan,
            "note": (
                "Control baseline. In years where the ladder beats the December "
                "deadline, buying everything in January often beats the ladder "
                "by even more — i.e. the apparent edge is largely a directional "
                "bet on rising carbon prices (being long earlier), not laddering "
                "skill. Disclosed deliberately so the result is not overclaimed."
            ),
        },
    }

    # ── 2023 showcase block (the real Feb peak / Nov trough spike) ──
    showcase_year = 2023
    showcase_row = next((r for r in per_year if r["year"] == showcase_year), None)
    showcase = None
    if showcase_row is not None:
        feb_peak = by_year[showcase_year][2]
        nov_trough = by_year[showcase_year][11]
        showcase = {
            "year": showcase_year,
            "narrative": (
                f"EUA spiked to EUR {feb_peak:.2f} in Feb {showcase_year}, fell to "
                f"EUR {nov_trough:.2f} by Nov. A single deadline buy was a coin-flip "
                f"on timing; the ladder averaged EUR {showcase_row['ladder_avg_price']:.2f}."
            ),
            "feb_peak_price": _round2(feb_peak),
            "nov_trough_price": _round2(nov_trough),
            "ladder_avg_price": showcase_row["ladder_avg_price"],
            "pct_saved_vs_deadline": showcase_row["pct_saved_vs_deadline"],
            "eur_saved_vs_deadline": showcase_row["eur_saved_vs_deadline"],
            "pct_avoided_vs_worst": showcase_row["pct_avoided_vs_worst"],
            "eur_avoided_vs_worst": showcase_row["eur_avoided_vs_worst"],
            "takeaway": (
                "In 2023 the ladder did NOT beat a lucky December buy, but it "
                "avoided EUR 2.13M of downside vs buying at the worst moment. The "
                "value is variance reduction, not guaranteed savings."
            ),
        }

    artifact = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "title": "EUA purchase timing backtest: laddered vs. deadline buy",
        "honesty_note": HONESTY_NOTE,

        "provenance": {
            "price_series": "data/raw/eua_prices_monthly.json",
            "price_series_label": "EUA monthly spot (EUR/tCO2)",
            "price_series_status": "real",
            "cross_check_series": "data/prepared/carbon_futures_monthly_mean.json",
            "cross_check_status": "real",
            "cross_check_note": (
                "Front carbon-futures monthly mean (Investing.com). Sensitivity "
                "reference only — it differs from spot (e.g. 2023-02 spot 97.40 "
                "vs futures-mean 92.08); not used for the headline numbers."
            ),
            "coverage": "2021-01 to 2026-05",
            "full_years_used": full_years,
            "excluded": excluded,
            "uses_forecast": False,
            "uses_synthetic_data": False,
        },

        "parameters": {
            "deficit_tons": DEFICIT_TONS,
            "price_unit": "EUR/tCO2",
            "ladder_tranches": LADDER_TRANCHES,
            "tranche_size_tons": _round2(DEFICIT_TONS / LADDER_TRANCHES),
            "compliance_window": "Jan(Y)..Dec(Y) calendar year",
            "deadline_month": "December of compliance year",
            "transaction_cost": 0,
            "discounting": "none",
            "strategy_fixed_in_advance": True,
            "assumptions_disclosed": [
                "EUR scales linearly with deficit_tons",
                "transaction costs excluded (conservative vs ladder)",
                "cost of capital excluded (conservative vs ladder)",
                "deadline modeled as December buy of the compliance year",
                "legal surrender date is Sep(Y+1)/May(Y+2); a December proxy is "
                "used and a true-deadline sensitivity makes the ladder look worse",
            ],
        },

        "strategies": {
            "ladder": (
                "Buy deficit/12 tons at each monthly price; "
                "cost = deficit * mean(12 monthly prices)"
            ),
            "deadline": (
                "Buy 100% of deficit at the December price; cost = deficit * price_Dec"
            ),
            "january_control": (
                "Buy 100% of deficit at the January price; cost = deficit * price_Jan. "
                "Control to expose whether the ladder edge is timing skill or a "
                "directional bet on rising prices."
            ),
            "worst_month": (
                "deficit * max(12 monthly prices) — worst single-shot timing (regret bound)"
            ),
            "best_month": (
                "deficit * min(12 monthly prices) — requires perfect foresight, "
                "NOT claimable as a saving"
            ),
        },

        "per_year": per_year,
        "showcase": showcase,
        "summary": summary,

        "headline": {
            "recommended_framing": (
                "Across 2021-2025, spreading the buy over the year beat waiting "
                f"until the deadline in {wins_dl} of {len(per_year)} years "
                "(it cost more in 2 years when prices fell), and in every year it "
                "avoided 8-31% of the cost of buying at the worst single moment. "
                "In the 2023 price spike it sidestepped EUR 2.1M of downside risk. "
                "The benefit is lower timing risk, not guaranteed savings."
            ),
            "do_not_say": "saves EUR 915k guaranteed",
        },

        "caveats": {
            "short": CAVEAT_SHORT,
            "method": CAVEAT_METHOD,
        },
    }
    return artifact


def main() -> None:
    artifact = build_artifact()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(artifact, f, indent=2)
        f.write("\n")

    # ── Self-check on the 2023 showcase (fail loud if the data shifts) ──
    sc = artifact["showcase"]
    assert sc is not None, "2023 showcase missing"
    assert sc["ladder_avg_price"] == 84.55, sc["ladder_avg_price"]
    assert sc["eur_avoided_vs_worst"] == 2_133_100, sc["eur_avoided_vs_worst"]
    assert artifact["summary"]["ladder_vs_deadline"]["wins"] == 3
    assert artifact["summary"]["ladder_vs_worst_month"]["always_non_negative"] is True

    print(json.dumps(artifact, indent=2))


if __name__ == "__main__":
    main()
