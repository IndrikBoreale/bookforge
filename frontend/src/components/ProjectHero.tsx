import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import { BookCheck, PenLine } from 'lucide-react'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import type { ProjectTab } from '../projectTab'
import { useApiData } from '../useApi'
import '../styles/projectHeader.css'
import AreaNav from './AreaNav'
import BookCover from './BookCover'
import ProjectCrumbs from './ProjectCrumbs'

/**
 * Project header: breadcrumbs, cover, title, labels, "continue writing", the areas with the
 * pages of the open one (`AreaNav`) and the open page's description.
 */
export default function ProjectHero({ project, tabs }: { project: Project; tabs: ProjectTab[] }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  // Errors are ignored: "continue writing" then opens the chapters tab.
  const chapters = useApiData(() => chaptersApi.listChapters(project.slug), [project.slug]).data
  const next = chapters?.find((c) => c.status !== 'approved')
  const [path, below] = useLocation().pathname.slice(base.length + 1).split('/')
  const tab = tabs.find((x) => x.path === path)
  // Described only on a tab's own page, not on pages below it (a chapter)
  const desc = below ? undefined : tab?.descKey

  return (
    <header className="hero project">
      <ProjectCrumbs project={project} tabs={tabs} chapters={chapters} />
      <div className="hero-main">
        <BookCover project={project} />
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
            <Link to={`${base}/export`} className="button secondary" title={t('shell.finishedHint')}>
              <BookCheck size={16} />
              {t('shell.finished')}
            </Link>
          ) : (
            <Link to={next ? `${base}/chapters/${next.number}` : `${base}/chapters`} className="button">
              <PenLine size={16} />
              {t('shell.continue')}
            </Link>
          )}
        </div>
      </div>
      <AreaNav project={project} tabs={tabs} open={tab} desc={desc && t(desc)} />
    </header>
  )
}
