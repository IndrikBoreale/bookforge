import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { BookLanguage, Genre, Project } from '../api'
import { seriesApi } from '../seriesApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import GenreOptions from './GenreOptions'

/** Creates a series, empty or from a book, and opens it. `loadError`: what the card around it could not load. */
export default function NewSeriesForm({ projects, loadError }: { projects: Project[]; loadError: unknown }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [fromProject, setFromProject] = useState('')
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre | ''>('')
  const { run, error: actionError } = useAction()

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
    <>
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
              <GenreOptions />
            </select>
          </>
        )}
        <button type="submit" disabled={!title.trim() || (!fromProject && !genre)}>
          {t('series.create')}
        </button>
      </form>
      <ErrorMessage error={[actionError, loadError]} />
    </>
  )
}
