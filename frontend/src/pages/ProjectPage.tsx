import { useTranslation } from 'react-i18next'
import { Link, Navigate, Route, Routes, useParams } from 'react-router-dom'
import { type Project } from '../api'
import { projectsApi } from '../projectsApi'
import { TABS } from '../projectTabs'
import ChapterView from '../components/ChapterView'
import { BudgetBanner } from '../components/CostsTab'
import { ErrorMessage } from '../components/ErrorMessage'
import ProjectHero from '../components/ProjectHero'
import { SeriesBanner } from '../components/SeriesPanels'
import VariantBanner from '../components/VariantBanner'
import { useApiData } from '../useApi'
import Skeleton from '../components/ui/Skeleton'
import type { Page } from '../page'


function ChapterRoute({ project }: { project: Project }) {
  const { number = '1' } = useParams()
  // The loaded project, not the slug of the address: that one changes before the new project is here.
  // Without the project in the key, unsaved text would move to the same chapter of the next project.
  return <ChapterView key={`${project.slug}/${number}`} project={project} number={Number(number)} />
}

export const page: Page = { path: '/projects/:slug/*' }

export default function ProjectPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const { data: project, setData: setProject, error } = useApiData(() => projectsApi.getProject(slug), [slug])

  if (error) return <ErrorMessage error={error} />
  if (!project) return <Skeleton />

  return (
    <main>
      <ProjectHero project={project} tabs={TABS} />
      {project.translation_of && (
        <p className="hint">
          {t('translation.banner')}{' '}
          <SourceLink slug={project.translation_of} />
        </p>
      )}
      <VariantBanner project={project} />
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

/** Link to a translation's source project, named by its title once loaded (slug until then). */
function SourceLink({ slug }: { slug: string }) {
  const { data } = useApiData(() => projectsApi.getProject(slug), [slug])
  return <Link to={`/projects/${encodeURIComponent(slug)}`}>{data?.title ?? slug}</Link>
}
