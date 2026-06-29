import { useEffect, useState } from 'react'
import { ScenarioProvider, useScenario } from '@/state/scenario'
import { api, getSourceState, onSourceChange, type View, type SourceState } from '@/data/api'
import type { EmissionsOutlook, HistoryPoint } from '@/data/types'
import { TopBar } from '@/components/TopBar'
import { AlertBanner } from '@/components/AlertBanner'
import { ShockDelta } from '@/components/ShockDelta'
import { CarbonEdgeTimeline } from '@/components/CarbonEdgeTimeline'
import { RecommendationCard } from '@/components/RecommendationCard'
import { PositionCard } from '@/components/PositionCard'
import { ExecutionPlanCard } from '@/components/ExecutionPlanCard'
import { MarketSnapshot } from '@/components/MarketSnapshot'
import { PriceForecastChart } from '@/components/PriceForecastChart'
import { DriverImportance } from '@/components/DriverImportance'
import { PolicyTimeline } from '@/components/PolicyTimeline'
import { ChannelRouter } from '@/components/ChannelRouter'
import { AuctionCalendar } from '@/components/AuctionCalendar'
import { ExecutionTimeline } from '@/components/ExecutionTimeline'
import { TimingLadder } from '@/components/TimingLadder'
import { SmartMatchFeed } from '@/components/SmartMatchFeed'
import { OrderBook } from '@/components/OrderBook'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { SourceBadge } from '@/components/StatusBadges'

function Splash() {
  return (
    <div className="grid min-h-[70vh] place-items-center">
      <div className="flex flex-col items-center gap-3">
        <div className="h-8 w-8 rounded-full border-2 border-border border-t-signal animate-spin" />
        <span className="text-sm text-muted">Routing the deficit across channels…</span>
      </div>
    </div>
  )
}

function Dashboard() {
  const { firmId, scenario, shockActive, setLivePosition } = useScenario()
  const [view, setView] = useState<View | null>(null)
  const [history, setHistory] = useState<HistoryPoint[]>([])
  const [outlook, setOutlook] = useState<EmissionsOutlook | null>(null)
  const [src, setSrc] = useState<SourceState>(getSourceState())

  useEffect(() => onSourceChange(setSrc), [])

  useEffect(() => {
    api.getHistory().then(setHistory)
  }, [])

  useEffect(() => {
    let on = true
    setOutlook(null)
    api.getEmissionsOutlook(firmId).then((o) => on && setOutlook(o))
    return () => {
      on = false
    }
  }, [firmId])

  useEffect(() => {
    let on = true
    api.getView(firmId, scenario).then((v) => {
      if (!on) return
      setView(v)
      // Publish the live position so the TopBar selector matches the live view.
      setLivePosition(v.position)
    })
    return () => {
      on = false
    }
  }, [firmId, scenario, setLivePosition])

  return (
    <div className="grid-overlay min-h-screen">
      <div className="relative z-[1]">
        <TopBar />
        <AlertBanner />
        {view && <ShockDelta diff={view.diff} active={shockActive} />}

        <main className="mx-auto max-w-[1500px] px-6 py-6">
          <div className="mb-4 flex items-center justify-end gap-2">
            <SourceBadge src={src} />
          </div>
          {!view || !history.length || !outlook ? (
            <Splash />
          ) : (
            <div className="grid grid-cols-12 gap-4 [&_.card]:h-full">
              {/* HERO — the causal chain on one axis: emissions → overshoot → plan + price */}
              <div className="col-span-12">
                <CarbonEdgeTimeline outlook={outlook} forecast={view.forecast} plan={view.plan} scenario={scenario} />
              </div>

              {/* Row A — recommendation · position · plan */}
              <div className="col-span-12 lg:col-span-4">
                <RecommendationCard recommendation={view.recommendation} scenario={scenario} />
              </div>
              <div className="col-span-12 lg:col-span-3">
                <PositionCard firm={view.firm} position={view.position} />
              </div>
              <div className="col-span-12 lg:col-span-5">
                <ExecutionPlanCard plan={view.plan} scenario={scenario} />
              </div>

              {/* Row B — price forecast, then the two driver lenses side by side */}
              <div className="col-span-12">
                <PriceForecastChart history={history} forecast={view.forecast} scenario={scenario} />
              </div>
              {/* What moves the price: Sybilion statistical signals vs. our ETS policy overlay */}
              <div className="col-span-12 lg:col-span-6">
                <DriverImportance drivers={view.drivers} />
              </div>
              <div className="col-span-12 lg:col-span-6">
                <PolicyTimeline events={view.policyEvents} />
              </div>

              {/* Row C — channel router · auction calendar */}
              <div className="col-span-12 lg:col-span-5">
                <ChannelRouter channels={view.channels} scenario={scenario} />
              </div>
              <div className="col-span-12 lg:col-span-7">
                <AuctionCalendar auctions={view.auctions} scenario={scenario} />
              </div>

              {/* Row D — execution timeline · timing ladder · market snapshot */}
              <div className="col-span-12 lg:col-span-6">
                <ExecutionTimeline plan={view.plan} />
              </div>
              <div className="col-span-12 lg:col-span-3">
                <TimingLadder ladder={view.ladder} recommendation={view.recommendation} />
              </div>
              <div className="col-span-12 lg:col-span-3">
                <MarketSnapshot history={history} forecast={view.forecast} scenario={scenario} />
              </div>

              {/* Row E — OTC desk · order book */}
              <div className="col-span-12 lg:col-span-7">
                <SmartMatchFeed matches={view.matches} scenario={scenario} />
              </div>
              <div className="col-span-12 lg:col-span-5">
                <OrderBook orders={view.orders} />
              </div>
            </div>
          )}

          <footer className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-4 text-[11px] text-muted">
            <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
              <SourceBadge src={src} />
              <span>
                {src.source === 'live'
                  ? src.forecastMode === 'live'
                    ? '· fresh Sybilion forecast · engine-routed plan'
                    : src.forecastMode === 'cache'
                      ? '· Sybilion forecast from cache (may be stale) · engine-routed plan'
                      : '· deterministic fallback forecast (Sybilion cache empty) · engine-routed plan'
                  : `· offline mock data${src.reason ? ` (${src.reason})` : ''}`}
                {src.historyMock && ' · EUA price history: mock'}
                {src.outlookMock && ' · emissions outlook: mock'}
                {' '}· counterparties &amp; order book simulated
              </span>
            </span>
            <span>Forecasts powered by the Sybilion probabilistic API</span>
          </footer>
        </main>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <ScenarioProvider>
        <Dashboard />
      </ScenarioProvider>
    </ErrorBoundary>
  )
}
