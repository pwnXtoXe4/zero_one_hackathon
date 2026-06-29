import { Component, type ErrorInfo, type ReactNode } from 'react'

interface Props {
  children: ReactNode
  /** Optional override for the fallback UI. */
  fallback?: ReactNode
}
interface State {
  error: Error | null
}

/**
 * Catches render-time errors anywhere in the dashboard tree and shows a friendly
 * message instead of a blank white page. A thin/odd backend payload that slips
 * past validation should degrade to this, not crash the whole app.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[CarbonEdge] dashboard crashed:', error, info.componentStack)
  }

  handleReload = () => {
    // Clear the error so a re-render is attempted; full reload if that fails.
    this.setState({ error: null })
    if (typeof window !== 'undefined') window.location.reload()
  }

  render() {
    if (this.state.error) {
      if (this.props.fallback) return this.props.fallback
      return (
        <div className="grid min-h-screen place-items-center p-6">
          <div className="max-w-md rounded-lg border border-border bg-surface p-6 text-center shadow-card">
            <div className="font-display text-lg font-semibold text-ink">Something went wrong</div>
            <p className="mt-2 text-sm text-muted">
              The dashboard hit an unexpected error while rendering — most likely an incomplete data
              payload. Your data is safe; try reloading.
            </p>
            <pre className="mt-3 max-h-28 overflow-auto rounded-md bg-surface2/60 p-2 text-left text-[11px] text-muted">
              {this.state.error.message}
            </pre>
            <button
              onClick={this.handleReload}
              className="mt-4 rounded-lg bg-signal/15 px-4 py-2 text-sm font-semibold text-signal transition-colors hover:bg-signal/25"
            >
              Reload
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
