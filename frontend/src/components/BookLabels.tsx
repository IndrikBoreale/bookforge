import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { seriesApi } from '../seriesApi'
import { useApiData } from '../useApi'

/** Genre, mixed-in genres, language and the series a book belongs to. */
export default function BookLabels({ project }: { project: Project }) {
  const { t } = useTranslation()
  const { series } = project
  // Until the series is loaded (or if that fails) the link shows its slug
  const title = useApiData(() => (series ? seriesApi.get(series) : Promise.resolve(null)), [series]).data?.title
  return (
    <div className="labels">
      {project.genre && <span className="badge">{t(`genre.${project.genre}`)}</span>}
      {project.extra_genres.map((g) => (
        <span key={g} className="badge">
          {t('genre.mixIn', { genre: t(`genre.${g}`) })}
        </span>
      ))}
      <span className="badge">{t(`language.${project.language}`)}</span>
      {series && (
        <span className="book-series">
          {t('series.volumeOf', { number: project.volume })} <Link to={`/series/${encodeURIComponent(series)}`}>{title ?? series}</Link>
        </span>
      )}
    </div>
  )
}
