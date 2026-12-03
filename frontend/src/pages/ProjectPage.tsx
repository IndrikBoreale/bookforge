import { useTranslation } from 'react-i18next'
import { Link, Navigate, Route, Routes, useParams } from 'react-router-dom'
import { type Project } from '../api'
import { projectsApi } from '../projectsApi'
import type { ProjectTab } from '../projectTab'
import ChapterView from '../components/ChapterView'
import { BudgetBanner } from '../components/CostsTab'
import { ErrorMessage } from '../components/ErrorMessage'
import ProjectHero from '../components/ProjectHero'
import { SeriesBanner } from '../components/SeriesPanels'
import { useApiData } from '../useApi'

// Every components/*Tab.tsx that exports `tab` becomes a project tab (see projectTab.ts).
const modules = import.meta.glob<{ tab?: ProjectTab }>('../components/*Tab.tsx', { eager: true })
const TABS = Object.values(modules)
  .flatMap((module) => (module.tab ? [module.tab] : []))
  .sort((a, b) => a.order - b.order)

function ChapterRoute({ project }: { project: Project }) {
  const { number = '1' } = useParams()
  return <ChapterView key={number} project={project} number={Number(number)} />
}

export default function ProjectPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const { data: project, setData: setProject, error } = useApiData(() => projectsApi.getProject(slug), [slug])

  if (error) return <ErrorMessage error={error} />
  if (!project) return <p className="muted">…</p>

  return (
    <main>
      <ProjectHero project={project} tabs={TABS} />
      {project.translation_of && (
        <p className="hint">
          {t('translation.banner')}{' '}
          <Link to={`/projects/${encodeURIComponent(project.translation_of)}`}>{project.translation_of}</Link>
        </p>
      )}
      <SeriesBanner project={project} onChanged={setProject} />
      <BudgetBanner slug={slug} />
      <Routes>
        <Route index element={<Navigate to="chapters" replace />} />
        <Route path="chapters/:number" element={<ChapterRoute project={project} />} />
        {TABS.map((tab) => (
          <Route key={tab.path} path={tab.path} element={tab.render({ project, slug, setProject })} />
        ))}
      </Routes>
    </main>
  )
}
