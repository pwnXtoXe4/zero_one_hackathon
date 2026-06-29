import * as mock from './mock'
import type {
  AuctionDay, ChannelOption, Driver, EmissionsOutlook, ExecutionPlan, Firm, ForecastPoint,
  HistoryPoint, LadderStep, Match, PolicyEvent, Position, Recommendation, Scenario, ScenarioDiff,
} from './types'

/**
 * BACKEND INTEGRATION
 * ───────────────────
 * Talks to the CarbonEdge FastAPI backend. A single POST to
 * `/decisions/scenario` returns baseline + shocked + diff (computed by the
 * src/engine execution optimizer on the live Sybilion forecast). If the
 * backend is unreachable or the engine is not connected, every call falls
 * back to the local mock (identical shape), so the UI never breaks on stage.
 *
 * Override the base URL with VITE_API_BASE (see frontend/.env.example).
 */
const getApiBase = (): string => {
  const configured = import.meta.env.VITE_API_BASE
  // In a production build a missing base almost always means a misconfig:
  // the bundle would silently fall back to localhost and never reach a backend.
  if (!configured && import.meta.env.PROD) {
    console.warn(
      '[CarbonEdge] VITE_API_BASE is not set in this production build — ' +
        'falling back to http://localhost:8000. Set VITE_API_BASE at build time ' +
        '(see frontend/.env.example) to point the UI at your deployed backend.',
    )
  }
  return configured ?? 'http://localhost:8000'
}
const API = getApiBase()
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** Where the rendered data came from, surfaced in the badge/footer for honesty. */
export type DataSource = 'live' | 'mock'
/** How the *price forecast* inside a live view was produced. The real live
 *  sentinel is 'live' (a fresh Sybilion forecast); 'cache' is a stored Sybilion
 *  forecast that may be stale; 'fallback'/'mock' are synthetic / deterministic. */
export type ForecastMode = 'live' | 'cache' | 'fallback' | 'mock'
export interface SourceState {
  source: DataSource
  forecastMode?: ForecastMode
  reason?: string // why we fell back, if we did
  /** True when the EUA price history fell back to mock (independent of the main view). */
  historyMock?: boolean
  /** True when the emissions outlook fell back to mock (independent of the main view). */
  outlookMock?: boolean
}
const FORECAST_MODES: readonly ForecastMode[] = ['live', 'cache', 'fallback', 'mock']
function normalizeForecastMode(v: unknown): ForecastMode | undefined {
  return typeof v === 'string' && (FORECAST_MODES as readonly string[]).includes(v)
    ? (v as ForecastMode)
    : undefined
}
let _state: SourceState = { source: 'mock', reason: 'backend not yet reached' }
const _listeners = new Set<(s: SourceState) => void>()
export function getSourceState(): SourceState {
  return _state
}
export function onSourceChange(fn: (s: SourceState) => void): () => void {
  _listeners.add(fn)
  return () => _listeners.delete(fn)
}
function setSource(s: SourceState) {
  _state = s
  _listeners.forEach((fn) => fn(_state))
}
/** Merge a partial update so secondary fallbacks (history/outlook) don't clobber
 *  the main view's source flag, and vice-versa. */
function patchSource(patch: Partial<SourceState>) {
  setSource({ ..._state, ...patch })
}

/** A network failure (backend down) vs a valid HTTP error response. */
class HttpError extends Error {
  constructor(public status: number, path: string) {
    super(`${path} → ${status}`)
  }
}
function isNetworkError(e: unknown): boolean {
  return e instanceof TypeError || (e instanceof Error && e.name === 'AbortError')
}
/** Human-readable reason for a fallback, used in source flags and console warns. */
function reasonOf(e: unknown): string {
  if (isNetworkError(e)) return 'backend unreachable'
  if (e instanceof HttpError) return `backend error (${e.status})`
  if (e instanceof ValidationError) return `malformed payload: ${e.message}`
  if (e instanceof Error) return e.message
  return 'unknown error'
}

interface ViewShape {
  firm: Firm
  position: Position
  plan: ExecutionPlan
  channels: ChannelOption[]
  auctions: AuctionDay[]
  diff: ScenarioDiff
  forecast: ForecastPoint[]
  drivers: Driver[]
  driverSource?: string
  policyEvents: PolicyEvent[]
  matches: Match[]
  currentPrice: number
  recommendation: Recommendation
  ladder: LadderStep[]
  orders: import('./types').Order[]
  /** Per-layer liveness from the backend enhancement block (optional in older payloads). */
  layerStatus?: import('./types').LayerStatus
}

/** Derive the headline recommendation from the engine's execution plan. */
function deriveRecommendation(plan: ExecutionPlan): Recommendation {
  const D = Math.abs(plan.deficitVolume) || 1
  const executed = plan.tranches.filter((t) => t.status === 'EXECUTE').reduce((s, t) => s + t.volume, 0)
  const lockNowPct = Math.max(0, Math.min(100, Math.round((executed / D) * 100)))
  const rationale = (plan.triggers ?? []).slice(0, 3)
  if (!rationale.length) rationale.push(plan.headline)
  return {
    action: plan.action,
    headline: plan.headline,
    lockNowPct: plan.side === 'LONG' ? 0 : lockNowPct,
    confidence: plan.confidence,
    rationale,
    costAtRisk: plan.expectedTotal,
    savingsVsNaive: plan.savingsVsNaive ?? plan.savingsVsBuyAllNow,
  }
}

/** Derive a Now/Scheduled/Reserve timing ladder from the engine tranches. */
function deriveLadder(plan: ExecutionPlan): LadderStep[] {
  const D = Math.abs(plan.deficitVolume) || 1
  const sum = (st: string) => plan.tranches.filter((t) => t.status === st).reduce((s, t) => s + t.volume, 0)
  const reserve = plan.channelMix.find((m) => m.key === 'WAIT')?.volume ?? 0
  const whenOf = (st: string, fb: string) => plan.tranches.find((t) => t.status === st)?.when ?? fb
  const steps: LadderStep[] = []
  const now = sum('EXECUTE')
  const sched = sum('SCHEDULED')
  if (now > 0) steps.push({ label: 'Secure now', pct: Math.round((now / D) * 100), when: whenOf('EXECUTE', 'This week'), note: 'Execute immediately across the cheapest routed channels' })
  if (sched > 0) steps.push({ label: 'Scheduled', pct: Math.round((sched / D) * 100), when: whenOf('SCHEDULED', 'Next auction'), note: 'Place at the scheduled auction / broker window' })
  if (reserve > 0) steps.push({ label: 'Reserve', pct: Math.round((reserve / D) * 100), when: 'On trigger', note: 'Held — release if the price trigger fires' })
  return steps
}

function mapOutlook(d: any): EmissionsOutlook {
  return {
    companyId: d.company_id, company: d.company, unit: d.unit, year: d.year,
    source: d.source, freeAllocation: d.free_allocation,
    annualEmissionsP50: d.annual_emissions_p50, annualDeficitP50: d.annual_deficit_p50,
    months: d.months, overshoot: d.overshoot ?? null,
  }
}

async function jget(path: string): Promise<any> {
  const r = await fetch(`${API}${path}`)
  if (!r.ok) throw new HttpError(r.status, `GET ${path}`)
  return r.json()
}
async function jpost(path: string, body: unknown): Promise<any> {
  const r = await fetch(`${API}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new HttpError(r.status, `POST ${path}`)
  return r.json()
}

function mapFirm(c: any): Firm {
  return {
    id: c.id, name: c.name, sector: c.sector,
    baselineEmissions: c.forecast_emissions, freeAllocation: c.free_allocation, holdings: c.current_allowances,
  }
}
function mapHistory(rows: any[]): HistoryPoint[] {
  return rows.map((r) => {
    const [y, m] = String(r.date).split('-')
    return { month: `${y}-${m}`, label: `${MONTHS[+m - 1]} '${y.slice(2)}`, price: r.price }
  })
}
function mapPosition(decision: any, firmId: string): Position {
  const p = decision.position ?? {}
  const side = (p.side ?? p.status) as 'SHORT' | 'LONG'
  const mag = Math.abs(p.deficit ?? p.net_position ?? 0)
  return {
    firmId,
    forecastEmissions: p.required_allowances ?? 0,
    deficit: side === 'SHORT' ? mag : -mag,
    side,
    confidence: decision.plan?.confidence ?? 'medium',
  }
}

/** Raised when a 200 OK payload is structurally present but its key numeric
 *  fields are not trustworthy. Distinct from HttpError so we can surface
 *  "backend returned malformed data" rather than silently trusting it. */
class ValidationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ValidationError'
  }
}
const isFiniteNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

/**
 * Lightweight runtime validation of the live decision payload BEFORE we set
 * source='live'. No zod dependency is used — manual Number.isFinite / Array
 * guards keep this dep-free. Throws ValidationError on the first problem so the
 * caller falls back to mock AND records an observable reason.
 */
function assertValidDecision(decision: any): void {
  if (!decision || typeof decision !== 'object') throw new ValidationError('decision missing')
  const plan = decision.plan
  if (!plan || typeof plan !== 'object') throw new ValidationError('decision.plan missing')
  if (!isFiniteNum(plan.deficitVolume)) throw new ValidationError('plan.deficitVolume not finite')
  if (!isFiniteNum(plan.expectedTotal)) throw new ValidationError('plan.expectedTotal not finite')
  if (!Array.isArray(plan.tranches)) throw new ValidationError('plan.tranches not an array')
  if (!isFiniteNum(decision.currentPrice)) throw new ValidationError('currentPrice not finite')
  // forecast may legitimately be [] in fallback mode, but if present every
  // point must carry a finite p50 — otherwise the chart renders "€NaN".
  if (!Array.isArray(decision.forecast)) throw new ValidationError('forecast not an array')
  for (const f of decision.forecast) {
    if (!f || !isFiniteNum(f.p50)) throw new ValidationError('forecast point missing finite p50')
  }
}

function mockView(firmId: string, scenario: Scenario): ViewShape {
  const firm = mock.FIRMS.find((f) => f.id === firmId) ?? mock.FIRMS[0]
  // Offline mock: the routing tables (channels/auctions/OTC matches/order book)
  // are simulated, so tag every row illustrative to drive the "demo data" badge.
  const mark = <T,>(rows: T[], provenance: string): (T & { illustrative: boolean; provenance: string })[] =>
    rows.map((r) => ({ ...r, illustrative: true, provenance }))
  return {
    firm,
    position: mock.positionOf(firm),
    plan: mock.executionPlan(firm, scenario),
    channels: mark(mock.channels(firm, scenario), 'offline mock channel router'),
    auctions: mark(mock.auctions(firm, scenario), 'offline mock auction calendar'),
    diff: mock.scenarioDiff(firm),
    forecast: mock.forecast(scenario),
    drivers: mock.drivers(scenario),
    driverSource: mock.DRIVER_SOURCE,
    policyEvents: mock.policyEvents(scenario),
    matches: mark(mock.matches(firm, scenario), 'offline mock OTC desk'),
    currentPrice: mock.CURRENT_PRICE,
    recommendation: mock.recommendation(firm, scenario),
    ladder: mock.ladder(firm, scenario),
    orders: mark(mock.orders(), 'offline mock order book'),
  }
}

export const api = {
  async getFirms(): Promise<Firm[]> {
    try {
      return (await jget('/companies')).map(mapFirm)
    } catch {
      return mock.FIRMS
    }
  },

  async getHistory(): Promise<HistoryPoint[]> {
    try {
      const rows = (await jget('/market/eua-prices')).data
      if (!Array.isArray(rows) || !rows.length) throw new ValidationError('eua-prices empty')
      const mapped = mapHistory(rows)
      patchSource({ historyMock: false })
      return mapped
    } catch (e) {
      // Don't silently swallow — record that price history is mock so the UI can say so.
      console.warn(`[CarbonEdge] EUA price history falling back to mock: ${reasonOf(e)}`)
      patchSource({ historyMock: true })
      return mock.history()
    }
  },

  async getEmissionsOutlook(firmId: string): Promise<EmissionsOutlook> {
    try {
      const outlook = mapOutlook(await jget(`/companies/${firmId}/emissions-outlook`))
      patchSource({ outlookMock: false })
      return outlook
    } catch (e) {
      console.warn(`[CarbonEdge] emissions outlook falling back to mock: ${reasonOf(e)}`)
      patchSource({ outlookMock: true })
      const firm = mock.FIRMS.find((f) => f.id === firmId) ?? mock.FIRMS[0]
      return mock.emissionsOutlook(firm)
    }
  },

  async getView(firmId: string, scenario: Scenario): Promise<ViewShape> {
    try {
      const [company, scen] = await Promise.all([
        jget(`/companies/${firmId}`),
        jpost('/decisions/scenario', { company_id: firmId, event: 'msr_auction_cut', forecast_source: 'cache' }),
      ])
      const sc = scen.scenario
      if (!sc || !sc.baseline) throw new Error('engine not connected: no scenario payload')
      const decision = scenario === 'shock' ? sc.shocked : sc.baseline
      // Validate the key numeric fields BEFORE trusting this as a live source.
      // On failure this throws → the catch below falls back to mock AND records why.
      assertValidDecision(decision)
      setSource({ ..._state, source: 'live', forecastMode: normalizeForecastMode(decision.forecastMode) })
      const plan = decision.plan as ExecutionPlan
      return {
        firm: mapFirm(company),
        position: mapPosition(decision, firmId),
        plan,
        channels: decision.channels as ChannelOption[],
        auctions: decision.auctions as AuctionDay[],
        diff: sc.diff as ScenarioDiff,
        forecast: decision.forecast as ForecastPoint[],
        drivers: decision.drivers as Driver[],
        driverSource: decision.driverSource as string | undefined,
        policyEvents: (decision.policyEvents as PolicyEvent[]) ?? mock.policyEvents(scenario),
        matches: decision.matches as Match[],
        currentPrice: decision.currentPrice as number,
        recommendation: deriveRecommendation(plan),
        ladder: deriveLadder(plan),
        // No public live order book exists — these are simulated even on the live path.
        orders: mock.orders().map((o) => ({ ...o, illustrative: true, provenance: 'simulated order book' })),
        // Enhancement-layer liveness (optional in older payloads — guard defensively).
        layerStatus: (decision.enhancement?.layerStatus ?? decision.layerStatus) as
          | import('./types').LayerStatus
          | undefined,
      }
    } catch (e) {
      // Network failure → backend is simply down. HTTP error / malformed payload
      // → surface a clearer reason. Either way we fall back to the mock so the
      // stage demo never breaks, but the badge/footer make the source explicit.
      const reason = reasonOf(e)
      console.warn(`[CarbonEdge] falling back to mock data: ${reason}`)
      // Preserve secondary flags (history/outlook) but mark the view mock and
      // its forecast synthetic so the badge degrades honestly.
      setSource({ ..._state, source: 'mock', forecastMode: 'mock', reason })
      return mockView(firmId, scenario)
    }
  },
}

export type View = ViewShape
