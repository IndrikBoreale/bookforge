import { useTranslation } from 'react-i18next'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { setUiLanguage, SUPPORTED_LANGUAGES, type UiLanguage } from './i18n'
import Dashboard from './pages/Dashboard'
import ProjectPage from './pages/ProjectPage'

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
          <Route path="/projects/:slug/*" element={<ProjectPage />} />
        </Routes>
      </div>
    </BrowserRouter>
  )
}
