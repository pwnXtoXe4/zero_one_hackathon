import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import type { Position, Scenario } from '@/data/types'

interface Ctx {
  firmId: string
  setFirmId: (s: string) => void
  scenario: Scenario
  shockActive: boolean
  toggleShock: () => void
  reset: () => void
  /** Live position for the active firm, published by the dashboard once loaded.
   *  null while loading or when no live backend view is available. */
  livePosition: Position | null
  setLivePosition: (p: Position | null) => void
}

const ScenarioContext = createContext<Ctx | null>(null)

export function ScenarioProvider({ children }: { children: ReactNode }) {
  const [firmId, setFirmIdState] = useState('salzgitter_steel')
  const [scenario, setScenario] = useState<Scenario>('baseline')
  const [livePosition, setLivePosition] = useState<Position | null>(null)

  const value = useMemo<Ctx>(
    () => ({
      firmId,
      // Switching firms invalidates the previously published live position.
      setFirmId: (id: string) => {
        setFirmIdState(id)
        setLivePosition(null)
      },
      scenario,
      shockActive: scenario === 'shock',
      toggleShock: () => setScenario((s) => (s === 'shock' ? 'baseline' : 'shock')),
      reset: () => setScenario('baseline'),
      livePosition,
      setLivePosition,
    }),
    [firmId, scenario, livePosition],
  )

  return <ScenarioContext.Provider value={value}>{children}</ScenarioContext.Provider>
}

export function useScenario() {
  const v = useContext(ScenarioContext)
  if (!v) throw new Error('useScenario must be used within ScenarioProvider')
  return v
}
