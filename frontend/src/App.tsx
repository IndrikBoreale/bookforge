import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AppSidebar from './components/AppSidebar'
import CommandPalette from './components/CommandPalette'
import Dashboard from './pages/Dashboard'
import LearningPage from './pages/LearningPage'
import LibraryPage from './pages/LibraryPage'
import StyleModelPage from './pages/StyleModelPage'
import ProjectPage from './pages/ProjectPage'
import CostsPage from './pages/CostsPage'
import SeriesPage from './pages/SeriesPage'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app">
        <AppSidebar />
        <div className="app-main">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/library" element={<LibraryPage />} />
            <Route path="/learning" element={<LearningPage />} />
            <Route path="/style-model" element={<StyleModelPage />} />
            <Route path="/costs" element={<CostsPage />} />
            <Route path="/projects/:slug/*" element={<ProjectPage />} />
            <Route path="/series/:slug" element={<SeriesPage />} />
          </Routes>
        </div>
      </div>
      <CommandPalette />
    </BrowserRouter>
  )
}
