import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import type { ProjectTab } from '../projectTab'
import { useApiData } from '../useApi'
import '../styles/projectHeader.css'
import AreaNav from './AreaNav'

/**
 * Project header, one line: title (leads to the overview), areas, settings. Below it, quieter, the
 * pages of the open area and what the open page is about; on a chapter, which one it is.
 */
export default function ProjectHero({ project, tabs }: { project: Project; tabs: ProjectTab[] }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  const [path, below] = useLocation().pathname.slice(base.length + 1).split('/')
  const open = tabs.find((tab) => tab.path === path)
  // Costs, or a page this kind of project has no link to: its name stands before the description
  const linked = open?.path === 'settings' || (open?.area && (open.visible?.(project) ?? true))

  return (
    <header className="hero project">
      <h1 title={project.title}>
        <Link to={`${base}/overview`}>{project.title}</Link>
      </h1>
      <AreaNav
        project={project}
        tabs={tabs}
        open={open}
        desc={
          /^\d+$/.test(below ?? '') ? (
            <ChapterName slug={project.slug} number={Number(below)} />
          ) : (
            open?.descKey && (
              <>
                {!linked && <strong>{t(open.labelKey)}</strong>} {t(open.descKey)}
              </>
            )
          )
        }
      />
    </header>
  )
}

function ChapterName({ slug, number }: { slug: string; number: number }) {
  const { t } = useTranslation()
  // Errors are ignored: then only the number is shown
  const chapters = useApiData(() => chaptersApi.listChapters(slug), [slug]).data
  const label = t('chapters.label', { number })
  const title = chapters?.find((c) => c.number === number)?.title
  return <span aria-current="page">{title ? `${label}: ${title}` : label}</span>
}
