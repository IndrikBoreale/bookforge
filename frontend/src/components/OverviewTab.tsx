import { ChevronRight, Compass } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { useCostUpdates } from '../costUpdates'
import { overviewApi } from '../overviewApi'
import { STEPS } from '../overviewSteps'
import type { ProjectTab } from '../projectTab'
import '../styles/overview.css'
import { useApiData } from '../useApi'
import { useCover } from '../useCover'
import ActivityFeed from './ActivityFeed'
import BookCover from './BookCover'
import BookLabels from './BookLabels'
import CoverUpload from './CoverUpload'
import { ErrorMessage } from './ErrorMessage'
import { OverviewAreas, OverviewChapters, OverviewWaiting } from './OverviewLists'
import OverviewStep from './OverviewStep'
import Skeleton from './ui/Skeleton'

/** The first page of a book (M33): what comes next, its chapters and what waits for the author. */
export default function OverviewTab({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const { slug } = project
  const { data, error, reload } = useApiData(() => overviewApi.get(slug), [slug])
  // Whatever changes the book also announces changed costs: requests of any page, and jobs that end
  useCostUpdates(reload)
  const cover = useCover(project, onSaved)
  const [activity, setActivity] = useState(false)
  const base = `/projects/${encodeURIComponent(slug)}`
  const isNew = data?.chapters.length === 0

  return (
    <div className={`book-overview${isNew ? ' new' : ''}`}>
      <div className="overview-top">
        <div className="overview-cover">
          <BookCover project={project} alt={t('covers.alt', { title: project.title })} />
          <CoverUpload className="cover-change" busy={cover.busy} onFile={(file) => void cover.upload(file)}>
            {t(cover.uploading ? 'covers.uploading' : 'covers.action')}
          </CoverUpload>
        </div>
        <div className="overview-main">
          {data ? <OverviewStep project={project} step={data.step} /> : !error && <Skeleton lines={3} />}
          <BookLabels project={project} />
          {cover.uploaded && cover.info?.small && <p className="hint warn">{t('covers.small')}</p>}
          <ErrorMessage error={[...cover.error, error]} />
        </div>
      </div>

      {data && isNew && (
        <>
          <OverviewAreas current={STEPS[data.step.code].area} />
          {data.waiting.length > 0 && <OverviewWaiting base={base} waiting={data.waiting} />}
        </>
      )}
      {data && !isNew && (
        <div className="overview-columns">
          <OverviewChapters base={base} chapters={data.chapters} />
          <OverviewWaiting base={base} waiting={data.waiting} />
        </div>
      )}

      <div>
        <button type="button" className="ghost overview-more" aria-expanded={activity} onClick={() => setActivity((open) => !open)}>
          <ChevronRight size={16} aria-hidden />
          {t('overview.activity')}
        </button>
        {activity && <ActivityFeed slug={slug} />}
      </div>
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'overview',
  labelKey: 'areas.overview',
  order: 5,
  area: 'overview',
  icon: Compass,
  render: ({ project, setProject }) => <OverviewTab project={project} onSaved={setProject} />,
}
