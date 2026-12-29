import { createBrowserRouter, Route, RouterProvider, Routes } from 'react-router-dom'
import AppSidebar from './components/AppSidebar'
import CommandPalette from './components/CommandPalette'
import JobsProvider from './components/JobsProvider'
import UnsavedInputGuard from './components/ui/UnsavedInputGuard'
import { PAGES } from './nav'

function Shell() {
  return (
    <JobsProvider>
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
    </JobsProvider>
  )
}

// One route for everything: only a router made this way can hold back a navigation (`useBlocker`).
const router = createBrowserRouter([{ path: '*', element: <UnsavedInputGuard><Shell /></UnsavedInputGuard> }])

export default function App() {
  return <RouterProvider router={router} />
}
