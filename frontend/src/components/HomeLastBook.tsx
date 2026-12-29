import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { useCostUpdates } from '../costUpdates'
import { overviewApi } from '../overviewApi'
import { projectLabel } from '../projectLabel'
import '../styles/overview.css'
import { useApiData } from '../useApi'
import BookCover from './BookCover'
import BookLabels from './BookLabels'
import { ErrorMessage } from './ErrorMessage'
import OverviewStep from './OverviewStep'
import Skeleton from './ui/Skeleton'

/** The book edited last, large, with the same next step as on its overview. */
export default function HomeLastBook({ project, state, quiet }: { project: Project; state: string; quiet: boolean }) {
  const { t } = useTranslation()
  const { data, error, loading, reload } = useApiData(() => overviewApi.get(project.slug), [project.slug])
  useCostUpdates(reload)
  const to = `/projects/${encodeURIComponent(project.slug)}`
  return (
    <section className="overview-top home-last" aria-label={t('ui.lastProject')}>
      {/* The title beside it is the link for the keyboard and screen readers */}
      <Link to={to} className="overview-cover" tabIndex={-1} aria-hidden>
        <BookCover project={project} />
      </Link>
      <div className="overview-main">
        <h2>
          <Link to={to}>{projectLabel(project)}</Link>
        </h2>
        <p className="muted">{state}</p>
        {data ? <OverviewStep project={project} step={data.step} quiet={quiet} /> : !error && <Skeleton lines={3} />}
        {error != null && (
          <div className="stack">
            <ErrorMessage error={error} />
            <div>
              <button type="button" className="small secondary" disabled={loading} onClick={() => void reload()}>
                {t('ui.statsRetry')}
              </button>
            </div>
          </div>
        )}
        <BookLabels project={project} />
      </div>
    </section>
  )
}
