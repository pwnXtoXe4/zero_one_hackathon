import { useEffect, useMemo, useState } from 'react'
import { api, getSourceState, onSourceChange, type SourceState, type View } from '@/data/api'
import type { EmissionsOutlook } from '@/data/types'
import { eurM } from '@/lib/utils'
import { CHANNEL_COLOR, CHANNEL_LABEL } from '@/components/primitives'
import { OvershootChart } from '@/components/story/OvershootChart'
import backtest from '@/data/storyBacktest.json'

/** Curated demo set: a mid-size overshoot, a huge one, and a surplus (no buy). */
const FIRMS = [
  { id: 'lengerich_cement', name: 'Lengerich Cement', sector: 'Cement' },
  { id: 'salzgitter_steel', name: 'Salzgitter Steel', sector: 'Steel' },
  { id: 'nordzucker_food', name: 'Nordzucker (sugar)', sector: 'Food' },
]

function kt(v: number): string {
  if (Math.abs(v) >= 1e6) return (v / 1e6).toFixed(2).replace(/\.?0+$/, '') + ' Mt'
  return Math.round(v / 1e3) + ' kt'
}

/** Format an ISO bake timestamp as a German date ("23.07.2026"). */
export function bakedDate(iso?: string): string | null {
  if (!iso) return null
  const d = new Date(iso)
  return isNaN(+d) ? null : d.toLocaleDateString('de-AT', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

function SourceBadge({ src }: { src: SourceState }) {
  const green = { color: '#009B72', borderColor: 'rgba(0,155,114,0.35)', background: 'rgba(0,155,114,0.08)' }
  const amber = { color: '#D18500', borderColor: 'rgba(209,133,0,0.35)', background: 'rgba(209,133,0,0.08)' }
  const cls = 'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium'
  if (src.source === 'baked') {
    const date = bakedDate(src.bakedAt)
    return (
      <span className={cls} style={green} title="Statischer Daten-Snapshot — reale Emissions- und Preisdaten, beim Build eingefroren (kein Live-Backend)">
        <span className="h-1.5 w-1.5 rounded-full bg-current" />
        {date ? `Daten: Snapshot vom ${date}` : 'Daten: Snapshot'}
      </span>
    )
  }
  const live = src.source === 'live'
  return (
    <span
      className={cls}
      style={live ? green : amber}
      title={live ? 'Connected to the live CarbonCue engine (local backend)' : `Offline demo data — ${src.reason ?? 'backend not reached'}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {live ? 'live data' : 'offline demo'}
    </span>
  )
}

function Stat({ label, value, tone = 'ink', sub }: { label: string; value: string; tone?: 'ink' | 'amber' | 'signal'; sub?: string }) {
  const color = tone === 'amber' ? '#D18500' : tone === 'signal' ? '#009B72' : '#171C19'
  // Amber tiles carry the alarm — a 2px left accent ties them to the chart's wedge.
  const accent = tone === 'amber' ? 'border-l-2 border-amber pl-3.5' : ''
  return (
    <div className={`rounded-lg border border-border bg-surface2 px-4 py-3.5 ${accent}`}>
      <div className="text-eyebrow uppercase text-muted">{label}</div>
      <div className="mt-1.5 font-display text-stat font-semibold tabular-nums" style={{ color }}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted">{sub}</div>}
    </div>
  )
}

function Splash() {
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <div className="flex flex-col items-center gap-3">
        <div className="h-7 w-7 animate-spin rounded-full border-2 border-border border-t-signal" />
        <span className="text-sm text-muted">Loading the data…</span>
      </div>
    </div>
  )
}

export default function StoryPage() {
  const [firmId, setFirmId] = useState('lengerich_cement')
  const [outlook, setOutlook] = useState<EmissionsOutlook | null>(null)
  const [view, setView] = useState<View | null>(null)
  const [src, setSrc] = useState<SourceState>(getSourceState())

  useEffect(() => onSourceChange(setSrc), [])

  useEffect(() => {
    let on = true
    setOutlook(null)
    setView(null)
    Promise.all([api.getEmissionsOutlook(firmId), api.getView(firmId, 'baseline')]).then(([o, v]) => {
      if (!on) return
      setOutlook(o)
      setView(v)
    })
    return () => {
      on = false
    }
  }, [firmId])

  const derived = useMemo(() => {
    if (!outlook || !view) return null
    const held = view.firm.holdings
    const free = outlook.freeAllocation
    const emissions = outlook.annualEmissionsP50
    const available = free + held
    const netDeficit = Math.max(0, Math.round(emissions - available))
    const isShort = netDeficit > 0
    const cp = view.currentPrice || 80
    const estCost = netDeficit * cp
    const surrenderYear = outlook.year + 1
    return { held, free, emissions, available, netDeficit, isShort, cp, estCost, surrenderYear }
  }, [outlook, view])

  // The engine plan, summarised at the altitude a procurement manager cares
  // about: what to do, then the timing + channel + price of each window. We
  // deliberately omit per-tranche tonnage (the engine sizes off the company's
  // committed annual figure, the chart off the live forecast) and the engine's
  // analyst-jargon triggers (EPU z-scores) — neither belongs on this page.
  const planView = useMemo(() => {
    if (!view) return null
    const p = view.plan
    const verb =
      p.action === 'BUY' ? 'Buy now — cover the full gap'
        : p.action === 'LADDER' ? 'Ladder in — start now, spread the rest as the forecast updates'
          : p.action === 'SELL' ? 'Sell the surplus into strength'
            : 'Cover the gap'
    const byChannel = new Map<string, { when: string; price: number }>()
    for (const t of p.tranches.filter((t) => t.status !== 'WAIT')) {
      if (!byChannel.has(t.channel)) byChannel.set(t.channel, { when: t.when, price: t.price })
    }
    const windows = [...byChannel.entries()].map(([channel, v]) => ({
      channel: CHANNEL_LABEL[channel] ?? channel,
      color: CHANNEL_COLOR[channel] ?? '#69756F',
      when: v.when,
      price: v.price,
    }))
    return { verb, windows, confidence: p.confidence, hasReserve: !!p.channelMix.find((m) => m.key === 'WAIT') }
  }, [view])

  // Historical timing study (real EU-ETS spot prices, 2021-2025). The € figures
  // and the % band share ONE basis — both are a share of THIS company's spend —
  // so the headline euros can never disagree with the percentages shown. Always
  // a band/range with caveats, never a guaranteed future saving. See
  // data/prepared/story_backtest.json for full provenance.
  const btLine = useMemo(() => {
    if (!derived?.isShort) return null
    const w = backtest.ladder_vs_worst_month
    const spend = derived.estCost
    return {
      avoidedEurMean: (w.mean_pct / 100) * spend,
      avoidedEurMin: (w.min_pct / 100) * spend,
      avoidedEurMax: (w.max_pct / 100) * spend,
      avoidedMeanPct: w.mean_pct,
      avoidedMinPct: w.min_pct,
      avoidedMaxPct: w.max_pct,
      nYears: backtest.nYears,
      caveatShort: backtest.caveat_short,
      caveatMethod: backtest.caveat_method,
    }
  }, [derived])

  return (
    <div className="min-h-screen bg-bg text-ink">
      <header className="border-b border-border bg-surface/70 backdrop-blur">
        <div className="mx-auto flex max-w-[1040px] flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div className="flex items-baseline gap-2.5">
            <span className="font-display text-lg font-semibold tracking-tight">CarbonCue</span>
            <span className="hidden text-sm text-muted sm:inline">know your carbon gap before it costs you</span>
          </div>
          <div className="flex items-center gap-3">
            <SourceBadge src={src} />
            <select
              value={firmId}
              onChange={(e) => setFirmId(e.target.value)}
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm font-medium text-ink outline-none focus:border-signal"
            >
              {FIRMS.map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
            <a href="?view=dashboard" className="text-xs text-muted underline-offset-2 hover:text-ink hover:underline">
              full dashboard →
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1040px] px-6 py-7">
        {/* Landing intro for cold visitors — what CarbonCue is, before the demo */}
        <section className="card mb-8 p-5 sm:p-6" style={{ ['--card-accent' as any]: '#009B72' }}>
          <div className="text-eyebrow uppercase text-muted">CarbonCue · Entscheidungs-Infrastruktur für den EU-Emissionshandel</div>
          <p className="mt-2.5 max-w-[72ch] text-body text-ink/85">
            CarbonCue zeigt EU-ETS-pflichtigen Unternehmen, wie viele CO₂-Zertifikate ihnen am Jahresende
            voraussichtlich fehlen — bevor es teuer wird. Aus realen Emissionsdaten berechnen wir das
            erwartete Defizit mit kalibrierten Unsicherheitsbändern und einem nachvollziehbaren
            Beschaffungsplan, dessen Ziel ist, nie schlechter abzuschneiden als ein Sofortkauf.
            Keine Preisprognosen, keine Versprechen — nur Ihr Defizit, Ihre Frist und ein Plan.
            Die Demo darunter zeigt das anhand echter Emissionsdaten von Beispielwerken.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
            <a
              href="#demo"
              className="rounded-md border border-signal/40 bg-signal/10 px-3 py-1.5 font-medium text-signal transition-colors hover:bg-signal/15"
            >
              Demo ansehen ↓
            </a>
            <a href="mailto:kontakt@carboncue.at" className="text-muted underline-offset-2 hover:text-ink hover:underline">
              kontakt@carboncue.at
            </a>
          </div>
        </section>

        {!outlook || !view || !derived ? (
          <Splash />
        ) : (
          <div id="demo" className="flex scroll-mt-6 flex-col gap-8">
            {/* Hero + chart belong together — the whole idea in one breath */}
            <section className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                {derived.isShort ? (
                  <>
                    <h1 className="font-display text-hero font-semibold text-ink">
                      {outlook.company} runs short <span className="text-amber">{kt(derived.netDeficit)}</span> of CO₂ allowances this year.
                    </h1>
                    <p className="text-body text-muted">
                      {outlook.overshoot ? (
                        <>This year's free allowances run out around <span className="font-medium text-ink">{outlook.overshoot.expectedLabel}</span> — here's the gap, and the deadline to close it.</>
                      ) : (
                        <>It outpaces this year's free allocation — here's the gap, and the deadline to close it.</>
                      )}
                    </p>
                  </>
                ) : (
                  <h1 className="font-display text-hero font-semibold text-ink">
                    {outlook.company} stays within its free allowances all year — <span className="text-signal">nothing to buy</span>.
                  </h1>
                )}
              </div>

              {/* Hero chart */}
              <div className="card p-5" style={{ ['--card-accent' as any]: derived.isShort ? '#D18500' : '#009B72' }}>
                <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <span className="text-eyebrow uppercase text-muted">
                    cumulative emissions vs. allowances · {outlook.company} · {outlook.year}
                  </span>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
                    <span className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm" style={{ background: 'rgba(30,112,184,0.22)' }} />forecast band (p10–p90)</span>
                    <span className="flex items-center gap-1.5"><span className="inline-block h-0 w-4 border-t-2 border-dashed" style={{ borderColor: '#5D6A64' }} />free + held</span>
                    {derived.isShort && <span className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm" style={{ background: 'rgba(209,133,0,0.22)' }} />gap to buy</span>}
                  </div>
                </div>

                <OvershootChart outlook={outlook} plan={view.plan} available={derived.available} />

                <p className="mt-3 border-t border-border pt-3 text-xs text-muted">
                  Forecast emissions <span className="font-mono text-ink">{kt(derived.emissions)}</span> ·
                  this year's free allocation <span className="font-mono text-ink">{kt(derived.free)}</span> +
                  held in your registry account <span className="font-mono text-ink">{kt(derived.held)}</span> ={' '}
                  <span className="font-mono text-ink">{kt(derived.available)}</span> covered →{' '}
                  {derived.isShort
                    ? <><span className="font-mono text-amber">{kt(derived.netDeficit)}</span> to buy</>
                    : <span className="font-mono text-signal">covered, {kt(-(derived.emissions - derived.available))} surplus</span>}
                </p>
              </div>
            </section>

            {/* The three numbers that matter */}
            {derived.isShort ? (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Stat label="Allowances run out" tone="amber" value={outlook.overshoot?.expectedLabel ?? '—'} sub={outlook.overshoot ? `as early as ${outlook.overshoot.startLabel}` : undefined} />
                <Stat label="Gap to cover" tone="amber" value={kt(derived.netDeficit)} sub={`≈ ${eurM(derived.estCost)} at today's price`} />
                <Stat label="Cover by" value={`30 Sep ${derived.surrenderYear}`} sub="EU-ETS surrender deadline — miss it and the penalty is €100/t and you still owe the allowance" />
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Stat label="Position" tone="signal" value="Surplus" sub="no purchase required" />
                <Stat label="Spare allowances" tone="signal" value={kt(derived.available - derived.emissions)} sub="bankable or sellable" />
                <Stat label="Next review" value={`30 Sep ${derived.surrenderYear}`} sub="surrender deadline" />
              </div>
            )}

            {/* The plan + the payoff */}
            {derived.isShort ? (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
                <div className="card p-5 lg:col-span-3" style={{ ['--card-accent' as any]: '#009B72' }}>
                  <div className="mb-1 text-eyebrow uppercase text-muted">
                    How to close the gap · live engine plan{planView?.confidence ? <> · {planView.confidence} confidence</> : null}
                  </div>
                  <div className="mb-2 font-display text-base font-semibold text-ink">{planView?.verb}</div>
                  <p className="mb-3 text-xs text-muted">Sized to your {kt(derived.netDeficit)} forecast gap; the tranches below sum to it.</p>
                  <div className="flex flex-col gap-2">
                    {planView?.windows.map((w, i) => (
                      <div key={i} className="flex items-center justify-between rounded-lg border border-border bg-surface2/40 px-3 py-2 text-sm">
                        <div className="flex items-center gap-2.5">
                          <span className="h-2 w-2 rounded-full" style={{ background: w.color }} />
                          <span className="font-medium text-ink">{w.when}</span>
                          <span className="text-muted">{w.channel}</span>
                        </div>
                        <span className="font-mono text-ink">{w.price ? `~€${Math.round(w.price)} fwd` : '—'}</span>
                      </div>
                    ))}
                    {planView?.hasReserve && (
                      <div className="flex items-center gap-2.5 rounded-lg border border-dashed border-border px-3 py-2 text-sm text-muted">
                        <span className="h-2 w-2 rounded-full" style={{ background: CHANNEL_COLOR.WAIT }} />
                        reserve held — release on a price trigger
                      </div>
                    )}
                  </div>
                  <p className="mt-3 text-xs text-muted">Prices are mid-points of in-house calibrated uncertainty bands (random-walk + conformal), not quotes — refreshed with each data snapshot.</p>
                </div>

                <div className="card flex flex-col justify-center p-5 lg:col-span-2" style={{ ['--card-accent' as any]: '#009B72' }}>
                  <div className="text-eyebrow uppercase text-muted">Cost to cover</div>
                  <div className="mt-1 font-display text-figure font-semibold tabular-nums">{eurM(derived.estCost)}</div>
                  <div className="mt-1 text-xs text-muted">{kt(derived.netDeficit)} at €{Math.round(derived.cp)}/t today</div>
                  <p className="mt-4 border-t border-border pt-3 text-body text-ink/80">
                    Timing barely matters here — the calibrated band sits near-flat around €{Math.round(derived.cp)}. <span className="font-semibold text-ink">The value is certainty:</span> the exact gap and the 30 Sep {derived.surrenderYear} deadline.
                  </p>
                  {btLine && (
                    <details className="mt-3 border-t border-border pt-3 text-xs text-muted">
                      <summary className="cursor-pointer list-none text-body text-ink/80 [&::-webkit-details-marker]:hidden">
                        Backtested on 2021–2025 EU-ETS prices, spreading the buy <span className="font-semibold text-ink">avoided about {eurM(btLine.avoidedEurMean)} ({Math.round(btLine.avoidedMeanPct)}% of spend; {eurM(btLine.avoidedEurMin)}–{eurM(btLine.avoidedEurMax)} across {btLine.nYears} years)</span> vs buying at the worst single month, on a gap this size.{' '}
                        <span className="text-signal underline-offset-2 hover:underline">How we calculated this →</span>
                      </summary>
                      <p className="mt-2">{btLine.caveatShort}</p>
                      <p className="mt-2">{btLine.caveatMethod}</p>
                      <p className="mt-2 italic">Not a guarantee — past prices, not yours. Versus simply waiting for the deadline, the ladder won {backtest.ladder_vs_deadline.wins} of {btLine.nYears} years and lost {backtest.ladder_vs_deadline.losses}.</p>
                    </details>
                  )}
                </div>
              </div>
            ) : (
              <div className="card p-5" style={{ ['--card-accent' as any]: '#009B72' }}>
                <div className="font-display text-base font-semibold text-signal">No allowances to buy this year.</div>
                <p className="mt-1 text-sm text-muted">
                  {outlook.company} is forecast to stay under its free allocation plus banked allowances. CarbonCue would re-check at each data refresh and flag the moment that changes — and could sell the surplus into a price spike.
                </p>
              </div>
            )}

            {/* Honesty footer */}
            <footer className="mt-1 flex flex-col gap-2 border-t border-border pt-4 text-[11px] text-muted sm:flex-row sm:items-center sm:justify-between">
              <span>
                {src.source === 'live' ? (
                  <><span className="font-semibold text-signal">● live</span> — Climate-TRACE actuals · CarbonCue engine · real EUA price €{Math.round(derived.cp)}/t</>
                ) : src.source === 'baked' ? (
                  <><span className="font-semibold text-signal">● Snapshot{bakedDate(src.bakedAt) ? ` vom ${bakedDate(src.bakedAt)}` : ''}</span> — Climate-TRACE-Emissionsdaten · reale EUA-Preishistorie · CarbonCue-Engine</>
                ) : (
                  <><span className="font-semibold text-amber">● offline demo</span> — illustrative data ({src.reason})</>
                )}
              </span>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>Unsicherheitsbänder in-house kalibriert (random-walk + conformal) — keine Preisprognose</span>
                <a href="?view=impressum" className="underline-offset-2 hover:text-ink hover:underline">Impressum</a>
                <a href="?view=datenschutz" className="underline-offset-2 hover:text-ink hover:underline">Datenschutz</a>
              </span>
            </footer>
          </div>
        )}
      </main>
    </div>
  )
}
