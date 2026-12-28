import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation, useMatch } from 'react-router-dom'
import { Feather, Monitor, Moon, Search, Sun, type LucideIcon } from 'lucide-react'
import { useCoverChanged } from '../cover'
import { setUiLanguage, SUPPORTED_LANGUAGES } from '../i18n'
import { NAV, openPalette } from '../nav'
import { projectLabel } from '../projectLabel'
import { projectsApi } from '../projectsApi'
import { getTheme, setTheme, THEMES, type Theme } from '../theme'
import { useApiData } from '../useApi'
import BookCover from './BookCover'
import CostDisplay from './CostDisplay'
import JobTray from './JobTray'

const THEME_ICONS: Record<Theme, LucideIcon> = { system: Monitor, light: Sun, dark: Moon }
const RECENT = 5

export default function AppSidebar() {
  const { t, i18n } = useTranslation()
  const { pathname } = useLocation()
  const slug = useMatch('/projects/:slug/*')?.params.slug
  const series = useMatch('/series/:slug/*')?.params.slug
  // Reload when the author opens another project or comes back to the dashboard.
  const loaded = useApiData(() => projectsApi.listProjects(), [slug, pathname === '/'])
  useCoverChanged(loaded.reload)
  const projects = loaded.data ?? []
  const recent = [...projects].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, RECENT)
  const [theme, setThemeState] = useState<Theme>(getTheme)
  const ThemeIcon = THEME_ICONS[theme]

  function cycleTheme() {
    const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length]
    setTheme(next)
    setThemeState(next)
  }

  function cycleLanguage() {
    const index = SUPPORTED_LANGUAGES.indexOf(i18n.language as (typeof SUPPORTED_LANGUAGES)[number])
    setUiLanguage(SUPPORTED_LANGUAGES[(index + 1) % SUPPORTED_LANGUAGES.length])
  }

  return (
    <aside className="sidebar">
      <Link to="/" className="brand" title={t('app.tagline')}>
        <span className="logo">
          <Feather size={16} />
        </span>
        <span className="side-label">{t('app.title')}</span>
      </Link>
      <button className="side-search" onClick={openPalette} title={t('palette.open')}>
        <Search size={16} />
        <span className="side-label">{t('palette.search')}</span>
        <kbd className="side-label">{t('palette.shortcut')}</kbd>
      </button>
      <nav className="side-nav">
        {NAV.map(({ to, labelKey, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} title={t(labelKey)}>
            <Icon size={16} />
            <span className="side-label">{t(labelKey)}</span>
            {to === '/' && projects.length > 0 && <span className="count side-label">{projects.length}</span>}
          </NavLink>
        ))}
      </nav>
      {recent.length > 0 && (
        <nav className="side-nav side-recent">
          <p className="side-caption side-label">{t('shell.recent')}</p>
          {recent.map((p) => (
            <NavLink key={p.slug} to={`/projects/${encodeURIComponent(p.slug)}`} title={projectLabel(p)}>
              <BookCover project={p} size="mini" />
              <span className="side-label ellipsis">{projectLabel(p)}</span>
            </NavLink>
          ))}
        </nav>
      )}
      <div className="side-foot">
        <JobTray />
        <CostDisplay project={slug} series={series} />
        <div className="side-prefs">
          <button
            className="icon-btn"
            onClick={cycleTheme}
            title={`${t('theme.label')}: ${t(`theme.${theme}`)}`}
            aria-label={`${t('theme.label')}: ${t(`theme.${theme}`)}`}
          >
            <ThemeIcon size={16} />
          </button>
          <button
            className="icon-btn"
            onClick={cycleLanguage}
            title={`${t('language.label')}: ${t(`language.${i18n.language}`)}`}
            aria-label={`${t('language.label')}: ${t(`language.${i18n.language}`)}`}
          >
            {i18n.language.toUpperCase()}
          </button>
        </div>
      </div>
    </aside>
  )
}
