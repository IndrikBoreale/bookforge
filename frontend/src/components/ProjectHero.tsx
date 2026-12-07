import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { BookCheck, PenLine } from 'lucide-react'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import { coverColor, initials } from '../cover'
import { TAB_GROUPS, type ProjectTab } from '../projectTab'
import { useApiData } from '../useApi'
import ProjectCrumbs from './ProjectCrumbs'

/**
 * Project header: breadcrumbs, cover, title, labels, "continue writing", the grouped tab bar (settings
 * and costs as labelled buttons beside "continue writing") and the open tab's description.
 */
export default function ProjectHero({ project, tabs }: { project: Project; tabs: ProjectTab[] }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  // Errors are ignored: "continue writing" then opens the chapters tab.
  const chapters = useApiData(() => chaptersApi.listChapters(project.slug), [project.slug]).data
  const next = chapters?.find((c) => c.status !== 'approved')
  // Described only on a tab's own page, not on pages below it (a chapter)
  const openPath = useLocation().pathname.slice(base.length + 1).replace(/\/$/, '')
  const desc = tabs.find((tab) => tab.path === openPath)?.descKey
  const visible = tabs.filter((tab) => tab.visible?.(project) ?? true)
  // Settings and costs: labelled buttons in the header, so they never scroll out of the tab bar
  const meta = visible.filter((tab) => tab.group === 'meta')
  const groups = TAB_GROUPS.filter((g) => g !== 'meta')
    .map((group) => ({ group, items: visible.filter((tab) => tab.group === group) }))
    .filter((g) => g.items.length > 0)

  return (
    <header className="hero">
      <ProjectCrumbs project={project} tabs={tabs} chapters={chapters} />
      <div className="hero-main">
        <div className="cover" style={{ background: coverColor(project) }} aria-hidden>
          {initials(project.title)}
        </div>
        <div className="hero-text">
          <h1>{project.title}</h1>
          <div className="labels">
            {project.genre && <span className="badge">{t(`genre.${project.genre}`)}</span>}
            {project.extra_genres.map((g) => (
              <span key={g} className="badge">
                {t('genre.mixIn', { genre: t(`genre.${g}`) })}
              </span>
            ))}
            {project.series && (
              <Link to={`/series/${encodeURIComponent(project.series)}`} className="badge">
                {t('shell.volume', { number: project.volume })}
              </Link>
            )}
            <span className="badge">{t(`language.${project.language}`)}</span>
          </div>
        </div>
        <div className="hero-actions">
          {project.finished ? (
            <Link to={`${base}/book`} className="button secondary" title={t('shell.finishedHint')}>
              <BookCheck size={16} />
              {t('shell.finished')}
            </Link>
          ) : (
            <Link to={next ? `${base}/chapters/${next.number}` : `${base}/chapters`} className="button">
              <PenLine size={16} />
              {t('shell.continue')}
            </Link>
          )}
          {meta.map(({ path, labelKey, icon: Icon }) => (
            <NavLink key={path} to={`${base}/${path}`} className="button ghost">
              <Icon size={16} aria-hidden />
              {t(labelKey)}
            </NavLink>
          ))}
        </div>
      </div>
      <nav className="tabs grouped">
        {groups.map(({ group, items }, i) => (
          <Fragment key={group}>
            {i > 0 && <span className="tab-sep" aria-hidden />}
            <span className="tab-group">{t(`tabGroups.${group}`)}</span>
            {items.map(({ path, labelKey, icon: Icon }) => (
              <NavLink key={path} to={`${base}/${path}`}>
                <Icon size={15} />
                {t(labelKey)}
              </NavLink>
            ))}
          </Fragment>
        ))}
      </nav>
      {desc && <p className="tab-desc">{t(desc)}</p>}
    </header>
  )
}
