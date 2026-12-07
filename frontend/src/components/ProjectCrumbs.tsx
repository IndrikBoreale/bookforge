import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import type { Project } from '../api'
import type { Chapter } from '../chaptersApi'
import type { ProjectTab } from '../projectTab'
import { seriesApi } from '../seriesApi'
import { useApiData } from '../useApi'

type Crumb = { label: string; to: string }

/** "Up" path above the project hero: series › project › tab › chapter; every crumb but the last is a link. */
export default function ProjectCrumbs({ project, tabs, chapters }: { project: Project; tabs: ProjectTab[]; chapters?: Chapter[] | null }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  const [tabPath, number] = useLocation().pathname.slice(base.length + 1).split('/')
  // The series title once loaded; errors just leave the series crumb out
  const series = useApiData(
    () => (project.series ? seriesApi.get(project.series) : Promise.resolve(null)),
    [project.series],
  ).data
  const tab = tabs.find((x) => x.path === tabPath)
  const chapter = tabPath === 'chapters' && number ? chapters?.find((c) => c.number === Number(number)) : undefined

  const crumbs: Crumb[] = []
  if (project.series && series) crumbs.push({ label: series.title, to: `/series/${encodeURIComponent(project.series)}` })
  crumbs.push({ label: project.title, to: base })
  if (tab) crumbs.push({ label: t(tab.labelKey), to: `${base}/${tab.path}` })
  if (tabPath === 'chapters' && number) {
    const label = t('chapters.label', { number: Number(number) })
    crumbs.push({ label: chapter?.title ? `${label}: ${chapter.title}` : label, to: '' })
  }

  return (
    <nav className="crumbs" aria-label={t('shell.breadcrumbs')}>
      <ol>
        {crumbs.map((crumb, i) => (
          <li key={i}>
            {i < crumbs.length - 1 ? (
              <Link to={crumb.to}>{crumb.label}</Link>
            ) : (
              <span aria-current="page">{crumb.label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  )
}
