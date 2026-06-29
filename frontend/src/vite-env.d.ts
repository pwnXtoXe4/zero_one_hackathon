/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the CarbonEdge FastAPI backend, e.g. https://api.example.com. */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
