import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AppSidebar from './components/AppSidebar'
import CommandPalette from './components/CommandPalette'
import { PAGES } from './nav'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app">
        <AppSidebar />
        <div className="app-main">
          <Routes>
            {PAGES.map(({ path, Component }) => (
              <Route key={path} path={path} element={<Component />} />
            ))}
          </Routes>
        </div>
      </div>
      <CommandPalette />
    </BrowserRouter>
  )
}
