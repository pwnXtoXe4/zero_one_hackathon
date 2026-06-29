import { TrendingUp } from 'lucide-react'
import { Card, Sparkline, AnimatedNumber } from './primitives'
import type { ForecastPoint, HistoryPoint, Scenario } from '@/data/types'
import { CURRENT_PRICE } from '@/data/mock'

export function MarketSnapshot({
  history, forecast, scenario,
}: {
  history: HistoryPoint[]
  forecast: ForecastPoint[]
  scenario: Scenario
}) {
  const color = scenario === 'shock' ? '#D18500' : '#1E70B8'
  const spark = history.slice(-24).map((h) => h.price)

  // The backend legitimately returns forecast:[] in fallback mode — placeholder, no crash.
  if (!forecast?.length) {
    return (
      <Card className="flex flex-col justify-between gap-4 bg-[#F7FBFF]" style={{ '--card-accent': color } as React.CSSProperties}>
        <div className="flex items-start justify-between">
          <div>
            <span className="label">EUA spot price</span>
            <div className="font-display text-[32px] font-extrabold leading-none text-ink">€{CURRENT_PRICE.toFixed(2)}</div>
            <div className="mt-1 text-xs font-medium text-signal">▲ 1.4% today</div>
          </div>
          {spark.length >= 2 && <Sparkline data={spark} color="#009B72" />}
        </div>
        <div className="rounded-lg border border-border bg-surface2/45 p-3.5 text-sm text-muted">
          No forecast available
        </div>
      </Card>
    )
  }

  const last = forecast[forecast.length - 1]
  // Derive the headline % from the charted forecast vs today's spot — no hardcoded numbers.
  const deltaPct = CURRENT_PRICE > 0 ? ((last.p50 - CURRENT_PRICE) / CURRENT_PRICE) * 100 : 0
  const deltaLabel = (deltaPct >= 0 ? '+' : '') + Math.round(deltaPct) + '%'
  return (
    <Card className="flex flex-col justify-between gap-4 bg-[#F7FBFF]" style={{ '--card-accent': color } as React.CSSProperties}>
      <div className="flex items-start justify-between">
        <div>
          <span className="label">EUA spot price</span>
          <div className="font-display text-[32px] font-extrabold leading-none text-ink">€{CURRENT_PRICE.toFixed(2)}</div>
          <div className="mt-1 text-xs font-medium text-signal">▲ 1.4% today</div>
        </div>
        {spark.length >= 2 && <Sparkline data={spark} color="#009B72" />}
      </div>

      <div className="rounded-lg border border-border bg-surface2/45 p-3.5">
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted">Forecast · {last.label} 2026 (p50)</span>
          <TrendingUp size={14} style={{ color }} />
        </div>
        <div className="mt-1 flex items-baseline gap-2">
          <span className="font-display text-2xl font-bold" style={{ color }}>
            <AnimatedNumber value={last.p50} format={(n) => '€' + n.toFixed(0)} />
          </span>
          <span className="text-sm font-semibold" style={{ color }}>
            {deltaLabel}
          </span>
        </div>
      </div>
    </Card>
  )
}
