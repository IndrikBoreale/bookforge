import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { seriesApi } from '../seriesApi'
import { useApiData } from '../useApi'
import NewSeriesForm from './NewSeriesForm'

/** Dashboard card: list of series and creating a new one (empty or from a book). */
export default function SeriesCard({ projects }: { projects: Project[] }) {
  const { t } = useTranslation()
  const seriesList = useApiData(() => seriesApi.list(), [])
  const series = seriesList.data ?? []

  return (
    <section className="card">
      <h2>{t('series.heading')}</h2>
      <p className="muted">{t('series.intro')}</p>
      {series.length > 0 && (
        <ul className="project-list">
          {series.map((s) => (
            <li key={s.slug}>
              <Link to={`/series/${encodeURIComponent(s.slug)}`}>{s.title}</Link>
              <span className="muted">
                {t(`genre.${s.genre}`)} · {t('series.volumeCount', { count: s.volumes.length })}
              </span>
            </li>
          ))}
        </ul>
      )}
      <NewSeriesForm projects={projects} loadError={seriesList.error} />
    </section>
  )
}
