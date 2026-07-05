import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import StoryPage from './StoryPage'
import './index.css'

// Default to the focused "gap story" page; the full 18-card dashboard stays
// one URL away at ?view=dashboard for the deep-dive / fallback.
const view = new URLSearchParams(window.location.search).get('view')
const Root = view === 'dashboard' ? App : StoryPage

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
)
