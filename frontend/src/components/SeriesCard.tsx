import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useCostUpdates } from '../costUpdates'
import { seriesApi } from '../seriesApi'
import '../styles/overview.css'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'

/** The series on the home page; nothing as long as there is none. */
export default function SeriesCard() {
  const { t } = useTranslation()
  const { data, error, reload } = useApiData(() => seriesApi.list(), [])
  useCostUpdates(reload)
  if (!data?.length && !error) return null
  return (
    <section aria-labelledby="home-series">
      <h2 id="home-series">{t('home.series')}</h2>
      <ErrorMessage error={error} />
      <ul className="overview-rows">
        {data?.map((s) => (
          <li key={s.slug}>
            <Link to={`/series/${encodeURIComponent(s.slug)}`}>{s.title}</Link>
            <span className="muted">
              {t(`genre.${s.genre}`)} · {t('series.volumeCount', { count: s.volumes.length })}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
