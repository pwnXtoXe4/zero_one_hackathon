import type { SourceState } from '@/data/api'

/**
 * Honest data-source badge.
 *
 *  - GREEN  "Live"        only when source==='live' AND forecastMode==='live'
 *                         (a fresh Sybilion forecast on a live backend).
 *  - AMBER  "Cached …"    when forecastMode==='cache' (live backend, stale forecast).
 *  - GRAY   "Synthetic …" when forecastMode is 'fallback'/'mock' OR source is mock.
 */
export function SourceBadge({ src, className }: { src: SourceState; className?: string }) {
  const { source, forecastMode } = src
  const isLive = source === 'live' && forecastMode === 'live'
  const isCache = source === 'live' && forecastMode === 'cache'

  const [tone, dot, text, title] = isLive
    ? ['text-signal border-signal/35 bg-signal/10', '#009B72', 'Live', 'Live · fresh Sybilion forecast on a connected backend']
    : isCache
      ? ['text-amber border-amber/35 bg-amber/10', '#D18500', 'Cached forecast · may be stale', 'Live backend, but the price forecast is served from the Sybilion cache']
      : ['text-muted border-border bg-surface2/60', '#7D8983', 'Synthetic · demo', src.reason ? `Synthetic / demo data — ${src.reason}` : 'Synthetic / demo data']

  return (
    <span
      title={title}
      className={['inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium', tone, className]
        .filter(Boolean)
        .join(' ')}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: dot }} />
      {text}
    </span>
  )
}

/** Small "illustrative / demo data" badge for fabricated channel/auction/match/OTC rows. */
export function IllustrativeBadge({ provenance, className }: { provenance?: string; className?: string }) {
  return (
    <span
      title={provenance ? `Illustrative / demo data — ${provenance}` : 'Illustrative / demo data'}
      className={[
        'inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-muted',
        'border border-border bg-surface2/60',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      illustrative
    </span>
  )
}

/** True if any row in the list is flagged illustrative. */
export function anyIllustrative(rows: Array<{ illustrative?: boolean } | undefined> | undefined): boolean {
  return !!rows?.some((r) => r?.illustrative)
}
