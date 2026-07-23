import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import StoryPage from './StoryPage'
import { ImpressumPage, DatenschutzPage } from './LegalPage'
// Self-hosted fonts (DSGVO: no external font CDN requests).
import '@fontsource/hanken-grotesk/400.css'
import '@fontsource/hanken-grotesk/500.css'
import '@fontsource/hanken-grotesk/600.css'
import '@fontsource/hanken-grotesk/700.css'
import '@fontsource/hanken-grotesk/800.css'
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/ibm-plex-mono/500.css'
import '@fontsource/ibm-plex-mono/600.css'
import './index.css'

// Default to the focused "gap story" page; the full 18-card dashboard stays
// one URL away at ?view=dashboard for the deep-dive / fallback. Legal pages
// (?view=impressum / ?view=datenschutz) reuse the same query-param switch so
// the static host needs no rewrites.
const view = new URLSearchParams(window.location.search).get('view')
const Root =
  view === 'dashboard' ? App
    : view === 'impressum' ? ImpressumPage
      : view === 'datenschutz' ? DatenschutzPage
        : StoryPage

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
)
