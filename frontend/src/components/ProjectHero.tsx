import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import { projectAreas, type ProjectTab } from '../projectTab'
import { useApiData } from '../useApi'
import '../styles/projectHeader.css'
import { AreaNav, AreaPages } from './AreaNav'

/**
 * Project header, one line: title (leads to the overview), areas, settings. Below it, quieter, the
 * pages of the open area and what the open page is about; on a chapter, which one it is.
 */
export default function ProjectHero({ project, tabs }: { project: Project; tabs: ProjectTab[] }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  const [path, below] = useLocation().pathname.slice(base.length + 1).split('/')
  const open = tabs.find((tab) => tab.path === path)
  const settings = tabs.find((tab) => tab.path === 'settings')
  const areas = projectAreas(tabs, project)
  const pages = areas.find(({ area }) => area === open?.area)?.pages ?? []

  return (
    <header className="hero project">
      <div className="project-line">
        <h1 title={project.title}>
          <Link to={`${base}/overview`}>{project.title}</Link>
        </h1>
        <AreaNav base={base} areas={areas} open={open} settings={settings} />
      </div>
      <AreaPages base={base} pages={pages}>
        {below ? (
          <ChapterName slug={project.slug} number={Number(below)} />
        ) : (
          open?.descKey && (
            <p className="tab-desc">
              {/* A page without a link of its own here, e.g. the costs */}
              {!pages.includes(open) && open !== settings && <strong>{t(open.labelKey)}</strong>} {t(open.descKey)}
            </p>
          )
        )}
      </AreaPages>
    </header>
  )
}

function ChapterName({ slug, number }: { slug: string; number: number }) {
  const { t } = useTranslation()
  // Errors are ignored: then only the number is shown
  const chapters = useApiData(() => chaptersApi.listChapters(slug), [slug]).data
  const label = t('chapters.label', { number })
  const title = chapters?.find((c) => c.number === number)?.title
  return (
    <p className="tab-desc" aria-current="page">
      {title ? `${label}: ${title}` : label}
    </p>
  )
}
