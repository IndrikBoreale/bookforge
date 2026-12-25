import { createBrowserRouter, Route, RouterProvider, Routes } from 'react-router-dom'
import AppSidebar from './components/AppSidebar'
import CommandPalette from './components/CommandPalette'
import UnsavedInputGuard from './components/ui/UnsavedInputGuard'
import { PAGES } from './nav'

function Shell() {
  return (
    <>
      <div className="app">
        <AppSidebar />
        <div className="app-main">
          <UnsavedInputGuard>
            <Routes>
              {PAGES.map(({ path, Component }) => (
                <Route key={path} path={path} element={<Component />} />
              ))}
            </Routes>
          </UnsavedInputGuard>
        </div>
      </div>
      <CommandPalette />
    </>
  )
}

// One route for everything: only a router made this way can hold back a navigation (`useBlocker`).
const router = createBrowserRouter([{ path: '*', Component: Shell }])

export default function App() {
  return <RouterProvider router={router} />
}
