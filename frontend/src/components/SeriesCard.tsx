import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { GENRES, type BookLanguage, type Genre, type Project } from '../api'
import { seriesApi } from '../seriesApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'

/** Dashboard card: list of series and creating a new one (empty or from a book). */
export default function SeriesCard({ projects }: { projects: Project[] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const seriesList = useApiData(() => seriesApi.list(), [])
  const series = seriesList.data ?? []
  const [title, setTitle] = useState('')
  const [fromProject, setFromProject] = useState('')
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre | ''>('')
  const { run, error: actionError } = useAction()
  const error = actionError ?? seriesList.error

  const standalone = projects.filter((p) => !p.series && !p.translation_of && p.genre)

  async function create(e: FormEvent) {
    e.preventDefault()
    const created = await run(() =>
      seriesApi.create(
        fromProject
          ? { title: title.trim(), from_project: fromProject }
          : { title: title.trim(), language, genre: genre || undefined },
      ),
    )
    if (created) navigate(`/series/${encodeURIComponent(created.slug)}`)
  }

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
      <form className="inline-form" onSubmit={create}>
        <input
          aria-label={t('series.title')}
          placeholder={t('series.titlePlaceholder')}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          required
        />
        <select
          aria-label={t('series.fromProject')}
          value={fromProject}
          onChange={(e) => setFromProject(e.target.value)}
        >
          <option value="">{t('series.emptySeries')}</option>
          {standalone.map((p) => (
            <option key={p.slug} value={p.slug}>
              {t('series.startWith', { title: p.title })}
            </option>
          ))}
        </select>
        {!fromProject && (
          <>
            <select
              aria-label={t('projects.bookLanguage')}
              value={language}
              onChange={(e) => setLanguage(e.target.value as BookLanguage)}
            >
              <option value="de">{t('bookLanguage.de')}</option>
              <option value="en">{t('bookLanguage.en')}</option>
            </select>
            <select
              aria-label={t('projects.genre')}
              value={genre}
              onChange={(e) => setGenre(e.target.value as Genre)}
              required
            >
              <option value="" disabled>
                {t('genre.choose')}
              </option>
              {GENRES.map((g) => (
                <option key={g} value={g}>
                  {t(`genre.${g}`)}
                </option>
              ))}
            </select>
          </>
        )}
        <button type="submit" disabled={!title.trim() || (!fromProject && !genre)}>
          {t('series.create')}
        </button>
      </form>
      <ErrorMessage error={error} />
    </section>
  )
}
