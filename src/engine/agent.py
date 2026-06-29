"""CarbonEdge engine bridge.

THIN adapter — owns NO decision logic. It runs the real ``carbonedge``
enhancement pipeline (regime · EPU · driver · structural · demand + the
30k-company risk lambda + the CVaR procurement optimizer) and maps the resulting
``EnhancedDecision`` onto the camelCase view the API/frontend consume.

Not every enhancement layer is active on every request — ``decision.layer_status``
reports which ran ("live"/"neutral") vs were "inactive"/"fallback", and that map
is surfaced to the client so the UI never overstates the analysis. All five layers
are now wired: regime/EPU/demand plus structural (real ETS cap + verified
emissions) and driver (seeded from EUA-price proxies until real coal/gas feeds are
added — see _get_driver_monitor). A layer still reports "inactive"/"fallback" if
its input data is unavailable at runtime.

The pipeline decides WHEN to buy (a CVaR time-window ladder) and WHY. It does NOT
model execution *channels*, auction clearing prices or OTC counterparties — those
cards are ILLUSTRATIVE presentation (each row carries ``illustrative: true`` +
``provenance``); only the procurement plan's volumes/costs are engine-derived.

If the carbonedge import fails (missing deps) this module fails to import and
``decision_adapter`` reports the engine as not connected — there is NO fallback
engine here, by design.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

# ── the real decision engine (no fallback) ───────────────────────
from carbonedge.decision_agent import run_decision_agent, EnhancedDecision
from carbonedge.sybilion_client import parse_forecast_response
from carbonedge.mac_curve import build_mac_curve
from carbonedge.config import COMPANY_PROFILE, CARBON_EXPOSURE
from carbonedge.regime_detector import RegimeMonitor
from carbonedge.enhancement.company_risk import CompanyRiskLayer
from carbonedge.adaptive import (
    ScenarioShift,
    ACCELERATED_ETS_REFORM,
    CBAM_ACCELERATION,
    ENERGY_PRICE_CRASH,
    recalculate_after_shift,  # noqa: F401  (exposed for the engine teammate)
)

# market data for the presentation-only cards (not part of the decision)
from src.api.services import market_service

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# msr_auction_cut / ets_cap_accelerated → tighter supply ; cbam → CBAM ; renewable → crash
SCENARIO_MAP: dict[str, Optional[ScenarioShift]] = {
    "msr_auction_cut": ACCELERATED_ETS_REFORM,
    "ets_cap_accelerated": ACCELERATED_ETS_REFORM,
    "ets_cap_loosened": None,
    "gas_price_spike": None,
    "industrial_demand_drop": None,
    "cbam_accelerated": CBAM_ACCELERATION,
    "renewable_energy_boom": ENERGY_PRICE_CRASH,
}

_CONFIDENCE = {"GREEN": "high", "YELLOW": "medium", "RED": "low"}
_DRIVER_SIGN = {
    "ets": 0.8, "reserve": 0.9, "msr": 0.9, "cbam": 0.7, "auction": 0.8,
    "gas": 0.6, "cap": 0.8, "carbon": 0.7, "renewable": -0.5, "industrial": 0.5,
}
_FILL = {"AUCTION": 0.80, "SPOT": 1.00, "RFQ": 0.95, "OTC": 0.90}


# ════════════════════════════════════════════════════════════════
#  Small presentation helpers (formatting only — no decisions)
# ════════════════════════════════════════════════════════════════

def _tons(n: float) -> str:
    return f"{n / 1000:.1f}k t" if abs(n) >= 1000 else f"{round(n)} t"


def _fmt_date(d: str) -> str:
    dt = datetime.strptime(d[:10], "%Y-%m-%d").date()
    return f"{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][dt.weekday()]} {dt.day:02d} {MONTHS[dt.month - 1]}"


def _sector_of(name: str) -> str:
    n = name.lower()
    for kw, sec in (("cement", "Cement"), ("steel", "Steel"), ("paper", "Paper"),
                    ("glass", "Glass"), ("broker", "Power"), ("energie", "Power")):
        if kw in n:
            return sec
    return "Chemicals"


def _q(qmap: dict, *keys: str, default: Optional[float] = None) -> Optional[float]:
    for k in keys:
        if k in qmap and qmap[k] is not None:
            return float(qmap[k])
    return default


def _eua_history() -> list[tuple[str, float]]:
    return [(d["date"], float(d["price"])) for d in market_service.get_eua_prices()["data"]]


def _clean(name: str) -> str:
    return " ".join(str(name).replace("�", "-").split()).strip(" -")


# ── forecast band (presentation parse of the 19 Sybilion quantiles) ──

def _forecast_points(forecast_dict: dict, mult: float = 1.0, band: float = 1.0) -> list[dict]:
    fs = (forecast_dict or {}).get("forecast", {}).get("data", {}).get("forecast_series", {})
    out: list[dict] = []
    for d in sorted(fs.keys()):
        pt = fs[d]
        q = pt.get("quantile_forecast", {})
        p50 = _q(q, "0.50", "0.5", default=pt.get("forecast"))
        if p50 is None:
            continue
        p50 = float(p50)
        p10 = _q(q, "0.10", "0.1", default=p50 * 0.94)
        p90 = _q(q, "0.90", "0.9", default=p50 * 1.06)
        raw = {
            "p05": _q(q, "0.05", default=p50 - (p50 - p10) * 1.25),
            "p25": _q(q, "0.25", default=p50 - (p50 - p10) * 0.55),
            "p50": p50,
            "p75": _q(q, "0.75", default=p50 + (p90 - p50) * 0.55),
            "p95": _q(q, "0.95", default=p50 + (p90 - p50) * 1.25),
        }
        # scenario shift: scale the level by `mult`, the spread by `band`
        shifted = {k: p50 * mult + (v - p50) * band * mult for k, v in raw.items()}
        mo = int(d[5:7])
        out.append({"month": d[:7], "label": MONTHS[mo - 1],
                    **{k: round(v, 1) for k, v in shifted.items()}})
    return out[:6]


def _interp(points: list[dict], month: str, key: str) -> float:
    for p in points:
        if p["month"] >= month:
            return p[key]
    return points[-1][key] if points else 0.0


# ── drivers (real Sybilion external_signals) ──────────────────────

def _drivers(forecast_dict: dict) -> list[dict]:
    data = (forecast_dict or {}).get("signals", {}).get("data", {})
    rows: list[dict] = []
    if isinstance(data, dict):
        for key, info in data.items():
            if not isinstance(info, dict):
                continue
            name = _clean(info.get("driver_name", key))
            overall = (info.get("importance", {}) or {}).get("overall")
            if isinstance(overall, dict) and overall.get("mean") is not None:
                imp = float(overall["mean"])  # already 0..100
                direction = ((info.get("direction", {}) or {}).get("overall", {}) or {}).get("mean")
                if direction is None:
                    direction = next((s for k, s in _DRIVER_SIGN.items() if k in name.lower()), 0.5)
            else:
                vals = [v.get("importance", 0) for v in (info.get("importance", {}) or {}).values() if isinstance(v, dict)]
                imp = round(max(vals or [0]) * 100)
                direction = next((s for k, s in _DRIVER_SIGN.items() if k in name.lower()), 0.5)
            rows.append({"name": name, "importance": round(max(0.0, min(100.0, float(imp)))),
                         "direction": round(max(-1.0, min(1.0, float(direction))), 3)})
    rows.sort(key=lambda d: -d["importance"])
    seen, top = set(), []
    for d in rows:
        if d["name"] in seen:
            continue
        seen.add(d["name"])
        top.append(d)
        if len(top) >= 8:
            break
    return top or [{"name": "EU ETS reform", "importance": 45, "direction": 0.8}]


# ════════════════════════════════════════════════════════════════
#  Map carbonedge EnhancedDecision → frontend view
# ════════════════════════════════════════════════════════════════

def _channel_for(horizon: int) -> str:
    return "SPOT" if horizon <= 1 else "AUCTION"


def _plan_from_decision(decision: EnhancedDecision, D: float, side: str, shock: bool,
                        forecast_points: list[dict] | None = None) -> dict:
    proc = decision.procurement
    strat = proc.strategy

    if side == "LONG":
        # Surplus position — the engine optimises PROCUREMENT (buy-side) only, so
        # do not dress its buy tranches up as a "sell plan". Emit an honest HOLD.
        return {
            "deficitVolume": round(D), "deficit": round(D), "side": side,
            "action": "HOLD",
            "confidence": _CONFIDENCE.get(decision.regime.level, "medium"),
            "headline": f"Surplus {_tons(D)} — no procurement needed; bank or sell as the floor rises.",
            "strategy": "HOLD", "channelMix": [], "tranches": [],
            "expectedTotal": 0, "expectedSpend": 0, "worstCase": 0, "worstCaseSpend": 0,
            "savingsVsBuyAllNow": 0, "savingsVsNaive": 0, "savingsVsYearEnd": 0,
            "tonsRequired": 0, "uncoveredTons": 0, "deferredLiability": 0,
            "triggers": list(decision.alert_triggers),
            "note": "Long/surplus position — sell-side execution is out of scope for this prototype.",
        }

    tranches: list[dict] = []
    mix: dict[str, int] = {}
    for i, w in enumerate(proc.windows):
        ch = _channel_for(w.horizon)
        when = {0: "Now", 1: "Now", 3: "Month 3", 6: "Month 6"}.get(w.horizon, f"Month {w.horizon}")
        status = "EXECUTE" if w.horizon <= 1 else "SCHEDULED"
        tranches.append({
            "id": f"t{i}", "when": when, "channel": ch, "volume": int(w.tons),
            "price": round(w.expected_price, 2),
            "maxBid": round(w.price_high, 2) if ch == "AUCTION" else None,
            "status": status,
            "reason": _clean(proc.reasoning)[:140] or f"{strat} window",
        })
        mix[ch] = mix.get(ch, 0) + int(w.tons)
    reserve = max(0, round(D) - sum(mix.values()))
    channel_mix = [{"key": k, "volume": v} for k, v in mix.items()]
    if reserve > max(500, 0.01 * D):
        channel_mix.append({"key": "WAIT", "volume": reserve})

    action = "BUY" if strat in ("LUMP_SUM", "FRONT_LOAD", "FREEZE") else "LADDER"
    strat_label = strat.replace("_", " ").lower()
    headline = (
        f"Secure {_tons(D)} now — {strat_label}" if action == "BUY"
        else f"Ladder {_tons(D)} — {strat_label} across windows"
    )
    # FREEZE only covers part of the obligation — make the uncovered compliance
    # gap explicit so the headline can't read as "done".
    if strat == "FREEZE" and getattr(proc, "uncovered_tons", 0):
        headline = (
            f"FREEZE — cover {_tons(proc.windows[0].tons if proc.windows else 0)} now; "
            f"{_tons(proc.uncovered_tons)} still required (deferred, not saved)"
        )

    # --- Compute savingsVsNaive: compare optimized cost against the naive ---
    # strategy of procrastinating (buying everything at year-end forecast price).
    # This is the most intuitive "naive" baseline: what would it cost if the firm
    # waited until the last moment? When the forecast is rising, buying now saves
    # money vs waiting, giving a positive savings figure.
    pts = forecast_points or []
    last_p50 = pts[-1]["p50"] if pts else decision.current_price
    naive_cost = D * max(decision.current_price, last_p50)
    savings_vs_naive = max(0, round(naive_cost - proc.total_cost_expected))

    # --- Compute savingsVsYearEnd: same baseline, kept as a separate field ---
    # for the ExecutionPlanCard which shows it alongside expectedTotal/worstCase.
    savings_vs_year_end = savings_vs_naive

    return {
        "deficitVolume": round(D),
        "deficit": round(D),
        "side": side,
        "action": action,
        "confidence": _CONFIDENCE.get(decision.regime.level, "medium"),
        "headline": headline,
        "strategy": strat,
        "channelMix": channel_mix,
        "tranches": tranches,
        "expectedTotal": round(proc.total_cost_expected),
        "expectedSpend": round(proc.total_cost_expected),
        "worstCase": round(proc.total_cost_worst_case),
        "worstCaseSpend": round(proc.total_cost_worst_case),
        "savingsVsBuyAllNow": round(proc.expected_savings),
        "savingsVsNaive": savings_vs_naive,
        "savingsVsYearEnd": savings_vs_year_end,
        # Compliance-gap fields (non-zero only for FREEZE): tons still owed and the
        # deferred euro liability, so a partial cover never reads as full coverage.
        "tonsRequired": int(getattr(proc, "tons_required", 0)) or round(D),
        "uncoveredTons": int(getattr(proc, "uncovered_tons", 0)),
        "deferredLiability": round(getattr(proc, "deferred_liability_eur", 0.0)),
        "triggers": list(decision.alert_triggers),
    }


def _channels_view(plan: dict, points: list[dict], side: str) -> list[dict]:
    """Presentation only — surface WHERE the carbonedge-routed volume lands.

    Price = the Sybilion near-term median ± a fixed market-microstructure spread
    (primary auctions clear just below the screen; spot carries an execution
    premium). There is NO risk/strategy/allocation logic here — the volumes come
    straight from the carbonedge plan's channel mix; this card only labels them.
    """
    mix = {m["key"]: m["volume"] for m in plan["channelMix"]}
    near_p50 = points[0]["p50"] if points else 0.0
    spreads = {"AUCTION": -0.55, "SPOT": 0.45, "RFQ": 0.0, "OTC": 0.0}  # market microstructure
    avail = {
        "AUCTION": sum(a["volume"] for a in market_service.get_auctions()),
        "SPOT": 10_000_000,
        "RFQ": 40_000,
        "OTC": sum(int(o["volume"]) for o in market_service.get_sell_offers()),
    }
    rows = []
    for key in ("AUCTION", "SPOT", "RFQ", "OTC"):
        rec = mix.get(key, 0)
        if rec == 0 and key not in ("SPOT", "AUCTION"):
            continue
        price = round(near_p50 + spreads[key], 1)
        rows.append({
            "key": key, "effCost": price, "expectedPrice": price, "fillProb": _FILL[key],
            "available": round(avail[key]), "recommendedVolume": round(rec),
            "reason": _channel_reason(key),
            # recommendedVolume is real (from the CVaR plan); price/fillProb/available
            # are illustrative microstructure assumptions, not measured execution data.
            "illustrative": True,
            "provenance": "Recommended volume from the CVaR plan; price/fill/availability illustrative.",
        })
    rows.sort(key=lambda r: (-r["recommendedVolume"], r["expectedPrice"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return rows


def _channel_reason(key: str) -> str:
    return {
        "AUCTION": "EEX primary auction — cheapest risk-adjusted route; sealed-bid, cap the bid.",
        "SPOT": "Secondary spot — immediate fill, no counterparty risk; priciest per tonne.",
        "RFQ": "Broker request-for-quote — flexible size for a scheduled tranche.",
        "OTC": "Bilateral offer — fast settlement, limited size.",
    }.get(key, "")


def _auctions_view(plan: dict, points: list[dict], side: str, shock: bool) -> list[dict]:
    target = sum(m["volume"] for m in plan["channelMix"] if m["key"] == "AUCTION")
    allocated = 0.0
    out = []
    for a in sorted(market_service.get_auctions(), key=lambda x: x["auction_date"]):
        d = a["auction_date"]
        p50 = _interp(points, d[:7], "p50")
        p75 = _interp(points, d[:7], "p75")
        clearing = a.get("expected_clearing_price") or p50
        if shock:
            clearing = round(clearing * 1.04, 1)
        tv = 0.0
        if side == "SHORT" and allocated < target:
            tv = min(float(a["volume"]) * (0.8 if shock else 1.0), target - allocated)
            allocated += tv
        out.append({
            "id": a["id"], "type": a["auction_type"], "date": d, "label": _fmt_date(d),
            "volume": round(float(a["volume"]) * (0.8 if shock else 1.0)),
            "expectedClearing": round(clearing, 1),
            "recommendedBid": round(p75 + (3.2 if shock else 0.0), 1) if (side == "SHORT") else None,
            "targetVolume": round(tv),
            "msrAffected": shock,
            # Volumes/cadence are real EEX figures; clearing price (no public
            # forecast exists) and recommended bid are model-derived from the
            # Sybilion band. Dates may be demo-shifted (see illustrativeDates).
            "illustrative": True,
            "illustrativeDates": bool(a.get("illustrative_dates")),
            "provenance": "Real EEX volume/cadence; clearing & bid derived from the Sybilion forecast band.",
        })
    return out[:8]


def _matches_view(shock: bool) -> list[dict]:
    out = []
    for o in market_service.get_sell_offers():
        rating = float(o.get("counterparty_rating", 0.9))
        out.append({
            "id": o["id"], "counterparty": o["seller_name"],
            "counterpartySector": _sector_of(o["seller_name"]), "side": "buy",
            "volume": int(o["volume"]), "price": round(float(o["price_per_eua"]) + (0.6 if shock else 0.0), 2),
            "timing": "NOW" if shock else "WAIT", "fit": round(rating * 100),
            "rationale": ("Lock before the squeeze — offer may be pulled" if shock
                          else f"{o.get('settlement_method', 'OTC')} · rating {rating:.2f}"),
            # Mock OTC counterparties — no public live order book exists.
            "illustrative": True,
            "illustrativeDates": bool(o.get("illustrative_dates")),
            "provenance": "Illustrative OTC offers (mock counterparties); dates demo-shifted.",
        })
    return out


# ── company → risk profile + regime warm-start ────────────────────

def _risk_profile(company: dict):
    em = float(company.get("forecast_emissions", 0))
    size = "large" if em >= 1_000_000 else "medium" if em >= 200_000 else "small"
    try:
        return CompanyRiskLayer().get_profile(str(company.get("sector", "")).lower(), size)
    except Exception:
        return None


def _regime_monitor(prices: list[float]) -> RegimeMonitor:
    rm = RegimeMonitor()
    naive = [prices[0]] + prices[:-1] if prices else []
    for p, n in zip(prices, naive):
        rm.update(p, n)
    return rm


# ── structural & driver inputs (cached; built lazily, static across requests) ──

_UNSET = object()
_FUNDAMENTAL_MODEL = _UNSET
_DRIVER_MONITOR = _UNSET


def _get_fundamental_model():
    """Lazily build the structural FundamentalModel from the REAL ETS cap
    schedule + verified-emissions CSV. Cached; None if the data is unavailable
    (then the structural layer reports 'inactive' instead of guessing)."""
    global _FUNDAMENTAL_MODEL
    if _FUNDAMENTAL_MODEL is _UNSET:
        try:
            from carbonedge.fundamental.cap_schedule import build_cap_schedule
            from carbonedge.fundamental.data_sources import load_ets_csv
            from carbonedge.fundamental.balance_model import FundamentalModel
            ed = load_ets_csv()
            _FUNDAMENTAL_MODEL = (
                FundamentalModel(cap_schedule=build_cap_schedule(), emissions_data=ed)
                if getattr(ed, "verified_emissions", None) else None
            )
        except Exception:
            _FUNDAMENTAL_MODEL = None
    return _FUNDAMENTAL_MODEL


def _get_driver_monitor(dates: list[str], prices: list[float]):
    """Lazily seed a DriverMonitor. Real coal/gas/MSCI-Energy feeds aren't wired
    yet, so — exactly as carbonedge.backtest does — we seed from EUA-price proxies
    (coal≈10% of EUA, gas≈3×coal, energy≈1.5% of EUA). Honest directional
    approximation; swap in real feeds to make the driver layer fully independent."""
    global _DRIVER_MONITOR
    if _DRIVER_MONITOR is _UNSET:
        try:
            from carbonedge.fundamental.driver_monitor import DriverMonitor
            dm = DriverMonitor(lookback=22)
            for d, p in zip(dates, prices):
                dm.update(d, max(1.0, p * 0.10), max(0.1, p * 0.015), max(1.0, p * 0.30))
            _DRIVER_MONITOR = dm
        except Exception:
            _DRIVER_MONITOR = None
    return _DRIVER_MONITOR


def _company_budget(company: dict) -> float:
    """Per-company annual abatement budget: the profile's €/tonne intensity
    (€2M / 500k t ≈ €4/t) scaled by the company's own emissions, instead of a
    flat €2M for every firm regardless of size."""
    try:
        per_ton = (float(COMPANY_PROFILE["annual_reduction_budget_eur"])
                   / float(COMPANY_PROFILE["baseline_emissions_tons_co2e"]))
        em = float(company.get("forecast_emissions", 0)) or float(
            COMPANY_PROFILE["baseline_emissions_tons_co2e"])
        return round(em * per_ton, 2)
    except Exception:
        return float(COMPANY_PROFILE["annual_reduction_budget_eur"])


# ════════════════════════════════════════════════════════════════
#  Core: run the real pipeline + assemble the view
# ════════════════════════════════════════════════════════════════

def _build_view(company: dict, position: dict, forecast: Optional[dict], shift: Optional[ScenarioShift]) -> dict:
    shock = shift is not None
    forecast = forecast or {}
    hist = _eua_history()
    prices = [p for _, p in hist]
    dates = [d for d, _ in hist]
    base_spot = prices[-1] if prices else 80.0
    current = (shift.new_ets_price if shift and shift.new_ets_price else base_spot)

    net = float(position.get("net_position", 0))
    side = "SHORT" if net < 0 else "LONG"
    D = abs(net) or float(CARBON_EXPOSURE["eu_ets_allowances_needed_annually"])

    # Parse the Sybilion forecast into carbonedge's ForecastResult, then run the
    # full 5-layer pipeline (CVaR optimizer + enhancement layers + risk lambda).
    fr = parse_forecast_response(
        forecast.get("forecast", {}),
        target_name="eu_ets_price",
        external_signals=forecast.get("signals"),
        backtest_metrics=forecast.get("backtest"),
    )
    if shift is not None:
        fr = shift.apply_to_forecast(fr)
    fr.current_value = current

    # All available layers now fire: structural (real ETS cap + verified
    # emissions) and driver (EUA-price proxy, see _get_driver_monitor) are wired
    # in alongside regime/EPU/demand. layer_status still reports any that fall
    # back to inactive (e.g. if the fundamental data file is missing).
    decision: EnhancedDecision = run_decision_agent(
        ets_forecast=fr,
        mac_curve=build_mac_curve(current_ets_price=current),
        budget=_company_budget(company),
        current_ets_price=current,
        allowances_needed=int(round(D)),
        regime_monitor=_regime_monitor(prices),
        historical_prices=prices,
        fundamental_model=_get_fundamental_model(),
        driver_monitor=_get_driver_monitor(dates, prices),
        risk_profile=_risk_profile(company),
        evaluation_date=date.today().isoformat(),
    )

    mult = shift.ets_forecast_multiplier if shift else 1.0
    band = shift.confidence_band_shrink if shift else 1.0
    points = _forecast_points(forecast, mult=mult, band=band)
    drivers = _drivers(forecast)
    plan = _plan_from_decision(decision, D, side, shock, forecast_points=points)

    mode = forecast.get("mode", "cache" if forecast.get("forecast") else "fallback")
    return {
        "currentPrice": round(current, 2),
        "forecastMode": mode,
        "forecast": points,
        "drivers": drivers,
        "driverSource": f"Sybilion external_signals ({mode})" if drivers else None,
        "channels": _channels_view(plan, points, side),
        "auctions": _auctions_view(plan, points, side, shock),
        "matches": _matches_view(shock),
        "plan": plan,
        "position": {
            "deficit": round(D), "side": side,
            **{k: position[k] for k in
               ("required_allowances", "available_allowances", "net_position", "status") if k in position},
        },
        # Full enhancement reasoning. `layerStatus` tells the client which layers
        # actually ran ("live"/"neutral") vs were inactive/fell back — so the UI
        # never claims a 5-layer analysis when fewer fired.
        "enhancement": {
            "layerStatus": dict(getattr(decision, "layer_status", {}) or {}),
            "regime": {"level": decision.regime.level, "multiplier": decision.regime.multiplier,
                       "advisory": decision.regime.advisory,
                       "focusAvailable": getattr(decision.regime, "focus_available", True)},
            "driverBias": {"signal": decision.driver_bias.signal, "bias": decision.driver_bias.bias},
            "demand": (None if decision.demand is None else
                       {"signal": decision.demand.signal, "pressure": decision.demand.demand_pressure,
                        "compositeYoY": decision.demand.composite_yoy_change_pct,
                        "divergence": decision.demand.sector_divergence, "reasoning": decision.demand.reasoning}),
            "riskProfile": (None if decision.risk_profile is None else
                            {"sector": decision.risk_profile.sector, "size": decision.risk_profile.size,
                             "lambda": decision.risk_profile.risk_adjusted_lambda,
                             "predictability": decision.risk_profile.predictability_score,
                             "peers": decision.risk_profile.peer_count}),
            "structural": (None if decision.structural is None else
                           {"signal": decision.structural.signal, "narrative": decision.structural.narrative}),
            "alerts": list(decision.alert_triggers),
            "budget": decision.budget_summary,
            "backtestMape": fr.backtest_accuracy,
        },
    }


def _avg_horizon_days(plan: dict) -> float:
    """Volume-weighted average purchase horizon (in days) from a plan's tranches."""
    acc = total = 0.0
    for t in plan.get("tranches", []):
        vol = float(t.get("volume", 0) or 0)
        when = str(t.get("when", "Now"))
        if when.lower().startswith("now"):
            months = 0.0
        else:
            digits = "".join(ch for ch in when if ch.isdigit())
            months = float(digits) if digits else 0.0
        acc += months * 30.44 * vol
        total += vol
    return acc / total if total > 0 else 0.0


def _diff(event: str, baseline: dict, shocked: dict, shift: Optional[ScenarioShift]) -> dict:
    extra = max(0, shocked["plan"]["expectedTotal"] - baseline["plan"]["expectedTotal"])
    # Derive the timing shift from the real volume-weighted horizons of the two
    # plans (negative = the shock pulls purchases earlier), not a constant.
    timing_shift = round(_avg_horizon_days(shocked["plan"]) - _avg_horizon_days(baseline["plan"]))
    return {
        "event": event,
        "mixBefore": baseline["plan"]["channelMix"],
        "mixAfter": shocked["plan"]["channelMix"],
        "timingShiftDays": timing_shift,
        "extraCostIfNoAdapt": round(extra),
        # A true "savings from adapting" needs a non-adapting counterfactual
        # (baseline allocation re-priced under the shock), which this prototype
        # does not compute — so this is the shocked plan's CVaR risk spread,
        # surfaced as an indicative figure only (illustrative flag below).
        "savingsFromAdapting": round(abs(shocked["plan"]["worstCase"] - shocked["plan"]["expectedTotal"])),
        "illustrative": True,
        "provenance": (
            "extraCostIfNoAdapt is the modelled baseline→shock cost delta; "
            "savingsFromAdapting is indicative only (no non-adapting counterfactual computed)."
        ),
        "narrative": shift.description if shift else "Scenario not modelled — baseline carried through unchanged.",
    }


# ════════════════════════════════════════════════════════════════
#  Public API (the decision_adapter contract)
# ════════════════════════════════════════════════════════════════

class CarbonEdgeAgent:
    """Runs the real carbonedge pipeline and returns the frontend view."""

    def run(self, company: dict, position: dict, forecast: Optional[dict] = None,
            forecast_source: str = "cache") -> dict:
        return _build_view(company, position, forecast, shift=None)


class ScenarioManager:
    def __init__(self, agent: CarbonEdgeAgent):
        self.agent = agent

    def run_scenario(self, company: dict, position: dict, forecast: Optional[dict],
                     event: str, forecast_source: str = "cache") -> dict:
        baseline = _build_view(company, position, forecast, shift=None)
        shift = SCENARIO_MAP.get(event)
        shocked = _build_view(company, position, forecast, shift=shift) if shift else baseline
        return {
            "event": event,
            "baseline": baseline,
            "shocked": shocked,
            "diff": _diff(event, baseline, shocked, shift),
        }
