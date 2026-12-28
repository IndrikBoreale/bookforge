import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation, useMatch } from 'react-router-dom'
import { Feather, Search } from 'lucide-react'
import { useCoverChanged } from '../cover'
import { NAV, openPalette } from '../nav'
import { projectLabel } from '../projectLabel'
import { projectsApi } from '../projectsApi'
import { hasFault, refreshSystemStatus, useSystemStatus } from '../systemStatus'
import { useApiData } from '../useApi'
import BookCover from './BookCover'
import CostDisplay from './CostDisplay'
import JobTray from './JobTray'

const RECENT = 5

export default function AppSidebar() {
  const { t } = useTranslation()
  const atHome = useLocation().pathname === '/'
  const slug = useMatch('/projects/:slug/*')?.params.slug
  const series = useMatch('/series/:slug/*')?.params.slug
  // Reload when the author opens another project or comes back to the dashboard.
  const loaded = useApiData(() => projectsApi.listProjects(), [slug, atHome])
  useCoverChanged(loaded.reload)
  const projects = loaded.data ?? []
  const recent = [...projects].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, RECENT)
  const status = useSystemStatus()
  // At the start and on the home page; the settings load it themselves
  useEffect(refreshSystemStatus, [atHome])

  const entry = ({ to, labelKey, icon: Icon, atBottom }: (typeof NAV)[number]) => {
    const fault = atBottom && hasFault(status)
    const name = fault ? `${t(labelKey)}: ${t('appSettings.fault')}` : t(labelKey)
    return (
      // The label is hidden in a narrow window, so the link says itself what the dot means
      <NavLink key={to} to={to} end={to === '/'} title={name} aria-label={fault ? name : undefined}>
        <Icon size={16} />
        <span className="side-label">{t(labelKey)}</span>
        {fault && <span className="side-fault" />}
        {to === '/' && projects.length > 0 && <span className="count side-label">{projects.length}</span>}
      </NavLink>
    )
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
        {NAV.filter((page) => !page.atBottom).map(entry)}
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
        <nav className="side-nav">{NAV.filter((page) => page.atBottom).map(entry)}</nav>
      </div>
    </aside>
  )
}
