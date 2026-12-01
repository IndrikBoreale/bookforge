import { useTranslation } from 'react-i18next'
import { BrowserRouter, Link, NavLink, Route, Routes } from 'react-router-dom'
import { setUiLanguage, SUPPORTED_LANGUAGES, type UiLanguage } from './i18n'
import Dashboard from './pages/Dashboard'
import LearningPage from './pages/LearningPage'
import LibraryPage from './pages/LibraryPage'
import StyleModelPage from './pages/StyleModelPage'
import ProjectPage from './pages/ProjectPage'
import CostsPage from './pages/CostsPage'
import SeriesPage from './pages/SeriesPage'

export default function App() {
  const { t, i18n } = useTranslation()

  return (
    <BrowserRouter>
      <div className="app">
        <header className="topbar">
          <Link to="/" className="brand">
            <h1>{t('app.title')}</h1>
            <p className="tagline">{t('app.tagline')}</p>
          </Link>
          <nav className="mainnav">
            <NavLink to="/" end>
              {t('nav.projects')}
            </NavLink>
            <NavLink to="/library">{t('nav.library')}</NavLink>
            <NavLink to="/learning">{t('nav.learning')}</NavLink>
            <NavLink to="/style-model">{t('nav.styleModel')}</NavLink>
            <NavLink to="/costs">{t('costs.nav')}</NavLink>
          </nav>
          <label className="lang">
            {t('language.label')}
            <select
              value={i18n.language}
              onChange={(e) => setUiLanguage(e.target.value as UiLanguage)}
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang} value={lang}>
                  {t(`language.${lang}`)}
                </option>
              ))}
            </select>
          </label>
        </header>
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
    </BrowserRouter>
  )
}
