import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './theme'
import './styles/tokens.css'
import './styles/layout.css'
import './styles/components.css'
import './styles/marketing.css'
import './styles/outline.css'
import './styles/timeline.css'
import './styles/diff.css'
import './styles/craft.css'
import './styles/autopilot.css'
import './styles/autofix.css'
import './styles/betaReaders.css'
import './styles/shell.css'
import './styles/ui.css'
import './styles/prefill.css'
import './styles/activity.css'
import './i18n'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
