import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation, useMatch } from 'react-router-dom'
import {
  Coins,
  Feather,
  FolderOpen,
  GraduationCap,
  Library,
  Monitor,
  Moon,
  Sparkles,
  Sun,
  type LucideIcon,
} from 'lucide-react'
import { costsApi } from '../costsApi'
import { coverColor, initials } from '../cover'
import { setUiLanguage, SUPPORTED_LANGUAGES } from '../i18n'
import { projectsApi } from '../projectsApi'
import { getTheme, setTheme, THEMES, type Theme } from '../theme'
import { useApiData } from '../useApi'
import { useMoney } from './useCosts'

const NAV: { to: string; labelKey: string; icon: LucideIcon }[] = [
  { to: '/', labelKey: 'nav.projects', icon: FolderOpen },
  { to: '/library', labelKey: 'nav.library', icon: Library },
  { to: '/learning', labelKey: 'nav.learning', icon: GraduationCap },
  { to: '/style-model', labelKey: 'nav.styleModel', icon: Sparkles },
  { to: '/costs', labelKey: 'costs.nav', icon: Coins },
]
const THEME_ICONS: Record<Theme, LucideIcon> = { system: Monitor, light: Sun, dark: Moon }
const RECENT = 5

/** Spend of the open project against its budget, or the total spend outside a project. */
function BudgetMeter({ slug }: { slug?: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  // Errors are ignored: the meter simply stays hidden.
  const project = useApiData(() => (slug ? costsApi.projectCosts(slug) : Promise.resolve(null)), [slug]).data
  const overall = useApiData(() => (slug ? Promise.resolve(null) : costsApi.overallCosts()), [slug]).data
  const budget = project?.budget
  if (!budget && !overall) return null
  const spent = budget ? budget.spent_usd : (overall?.total.cost_usd ?? 0)
  const limit = budget?.limit_usd ?? null
  const share = limit ? Math.min(1, spent / limit) : 0
  return (
    <Link to={slug ? `/projects/${encodeURIComponent(slug)}/costs` : '/costs'} className="budget-meter">
      <span className="row spread">
        <span>{t(slug ? 'shell.budget' : 'shell.spentTotal')}</span>
        <strong>{limit ? `${money(spent)} / ${money(limit)}` : money(spent)}</strong>
      </span>
      {limit != null && (
        <span className={`meter ${budget?.state ?? ''}`}>
          <span style={{ width: `${share * 100}%` }} />
        </span>
      )}
    </Link>
  )
}

export default function AppSidebar() {
  const { t, i18n } = useTranslation()
  const { pathname } = useLocation()
  const slug = useMatch('/projects/:slug/*')?.params.slug
  // Reload when the author opens another project or comes back to the dashboard.
  const projects = useApiData(() => projectsApi.listProjects(), [slug, pathname === '/']).data ?? []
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
            <NavLink key={p.slug} to={`/projects/${encodeURIComponent(p.slug)}`} title={p.title}>
              <span className="mini-cover" style={{ background: coverColor(p) }}>
                {initials(p.title)}
              </span>
              <span className="side-label ellipsis">{p.title}</span>
            </NavLink>
          ))}
        </nav>
      )}
      <div className="side-foot">
        <span className="side-label">
          <BudgetMeter slug={slug} />
        </span>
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
