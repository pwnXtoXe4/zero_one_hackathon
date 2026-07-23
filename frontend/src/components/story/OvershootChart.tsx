import {
  Area, CartesianGrid, ComposedChart, Line, ReferenceDot, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { EmissionsOutlook, ExecutionPlan } from '@/data/types'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** Compact tonnes label for the y-axis and callouts. */
function kt(v: number): string {
  if (Math.abs(v) >= 1e6) return (v / 1e6).toFixed(2).replace(/\.?0+$/, '') + ' Mt'
  return Math.round(v / 1e3) + ' kt'
}

/** Map an engine tranche's free-text `when` to a 2026 month label. */
function trancheMonth(when: string): string {
  const m = MONTHS.find((mm) => when.includes(mm))
  if (m) return m
  if (/month\s*6/i.test(when)) return 'Nov'
  if (/month\s*3/i.test(when)) return 'Aug'
  return 'Jun'
}

function Tip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  const get = (k: string) => payload.find((p: any) => p.dataKey === k)?.value
  const cum = get('cumP50')
  const base = get('cumBase')
  const span = get('cumSpan')
  const defSpan = get('defSpan')
  return (
    <div className="rounded-lg border border-border bg-surface/95 px-3 py-2 text-xs shadow-card">
      <div className="mb-1 font-medium text-ink">{label} 2026</div>
      {cum != null && (
        <div className="flex justify-between gap-4">
          <span className="text-muted">cumulative</span>
          <span className="font-mono text-ink">{kt(+cum)}</span>
        </div>
      )}
      {base != null && span != null && +span > 0 && (
        <div className="flex justify-between gap-4">
          <span className="text-muted">forecast band</span>
          <span className="font-mono text-ink">{kt(+base)} – {kt(+base + +span)}</span>
        </div>
      )}
      {defSpan != null && +defSpan > 0 && (
        <div className="flex justify-between gap-4">
          <span style={{ color: '#9A6300' }}>gap to buy</span>
          <span className="font-mono" style={{ color: '#9A6300' }}>{kt(+defSpan)}</span>
        </div>
      )}
    </div>
  )
}

/**
 * The hero chart. Cumulative 2026 emissions (Climate-TRACE actuals + in-house
 * calibrated forward band, p10–p90) rising into the flat "covered" line =
 * free allocation + allowances held.
 * Where the curve crosses, the company runs short — and the orange wedge between
 * the covered line and the emissions curve IS the tonnes it must buy.
 *
 * Honesty guardrail: the wedge and the crossing dot are both keyed off the same
 * `cumP50` vs `available` math that drives the headline `netDeficit` and the
 * "Gap to cover" stat tile — so the orange area, the number, and the sentence
 * can never disagree.
 */
export function OvershootChart({
  outlook, plan, available,
}: {
  outlook: EmissionsOutlook
  plan?: ExecutionPlan
  available: number // free allocation + allowances held (the line you must stay under)
}) {
  const short = plan?.side === 'SHORT'

  const data = outlook.months.map((m) => {
    const over = Math.max(0, m.cumP50 - available) // deficit height at this month
    return {
      label: m.label,
      cumP50: m.cumP50,
      cumBase: m.cumP10,
      cumSpan: m.cumP90 - m.cumP10,
      // deficit wedge: a band stacked from the covered line up to the median curve
      defBase: over > 0 ? available : null,
      defSpan: over > 0 ? over : null,
    }
  })

  // First month where cumulative median emissions reach the covered line.
  const crossIdx = data.findIndex((d) => d.cumP50 >= available)
  const cross = crossIdx >= 0 ? data[crossIdx] : null

  const exec = (plan?.tranches ?? []).filter((t) => t.status === 'EXECUTE')
  const securedNow = exec.reduce((s, t) => s + t.volume, 0)
  const buyMonth = exec.length ? trancheMonth(exec[0].when) : 'Jun'
  const buyPoint = data.find((d) => d.label === buyMonth)

  return (
    <div className="h-[280px] w-full sm:h-[360px]">
      <ResponsiveContainer>
        <ComposedChart data={data} margin={{ top: 18, right: 12, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="emBand" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#1E70B8" stopOpacity={0.22} />
              <stop offset="100%" stopColor="#1E70B8" stopOpacity={0.05} />
            </linearGradient>
            <linearGradient id="deficitFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#D18500" stopOpacity={0.26} />
              <stop offset="100%" stopColor="#D18500" stopOpacity={0.08} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#E6EDEA" strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="label" tick={{ fill: '#5D6A64', fontSize: 11 }} tickLine={false} axisLine={false} />
          <YAxis
            tick={{ fill: '#5D6A64', fontSize: 11 }} tickLine={false} axisLine={false}
            width={54} tickFormatter={kt} domain={[0, 'dataMax']} tickCount={4}
          />
          <Tooltip content={<Tip />} cursor={{ stroke: '#C9D5CF', strokeDasharray: '3 3' }} />

          {/* The line you must stay under: this year's free allocation + allowances held */}
          <ReferenceLine
            y={available} stroke="#5D6A64" strokeDasharray="6 4"
            label={{ value: `free + held — ${kt(available)}`, fill: '#5D6A64', fontSize: 10, position: 'insideBottomRight' }}
          />

          {/* Cumulative emissions: forecast band + median */}
          <Area dataKey="cumBase" stackId="em" stroke="none" fill="transparent" isAnimationActive={false} />
          <Area dataKey="cumSpan" stackId="em" stroke="none" fill="url(#emBand)" isAnimationActive={false} />

          {/* Deficit wedge — only renders where cumP50 > available. The orange
              area IS the tonnes to buy; floor = covered line, height = overshoot.
              Two direct <Area> children (no Fragment) so Recharts can classify them. */}
          {short && (
            <Area key="defBase" dataKey="defBase" stackId="def" stroke="none" fill="transparent" isAnimationActive={false} connectNulls={false} />
          )}
          {short && (
            <Area key="defSpan" dataKey="defSpan" stackId="def" stroke="none" fill="url(#deficitFill)" isAnimationActive={false} connectNulls={false} />
          )}

          <Line
            dataKey="cumP50" stroke="#1E70B8" strokeWidth={2.6} dot={false} isAnimationActive={false}
            activeDot={{ r: 4, stroke: '#FFFFFF', strokeWidth: 2 }}
          />

          {/* The moment the allowances run out — the emotional pivot of the story */}
          {short && cross && (
            <ReferenceDot
              x={cross.label} y={available}
              r={5} fill="#D18500" stroke="#FFFFFF" strokeWidth={2}
              label={{ value: 'allowances run out', position: 'top', fill: '#9A6300', fontSize: 11, fontWeight: 600 }}
            />
          )}

          {/* When the plan starts buying — timing, not volume (volume is in the stats).
              Green dashed (action/future) vs amber wedge (problem/now): distinct grammar.
              Direct children (no Fragment) so Recharts can classify them. */}
          {short && securedNow > 0 && (
            <ReferenceLine
              key="buyLine"
              x={buyMonth} stroke="#009B72" strokeWidth={1.5} strokeDasharray="4 3"
              label={{ value: 'buy plan starts', position: 'insideBottomLeft', fill: '#009B72', fontSize: 11, fontWeight: 600, dy: -4 }}
            />
          )}
          {short && securedNow > 0 && (
            <ReferenceDot
              key="buyDot"
              x={buyMonth} y={buyPoint?.cumP50 ?? available}
              r={4} fill="#009B72" stroke="#FFFFFF" strokeWidth={2}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
