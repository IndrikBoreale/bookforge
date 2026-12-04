import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './theme'
import './styles/tokens.css'
import './styles/layout.css'
import './styles/components.css'
import './styles/shell.css'
import './styles/ui.css'
// Feature stylesheets (styles/<feature>.css) are imported by the component that owns them.
import './i18n'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
