import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { BookLanguage, Genre, Project } from '../api'
import { seriesApi } from '../seriesApi'
import { useCreateForm } from '../useCreateForm'
import { ErrorMessage } from './ErrorMessage'
import GenreOptions from './GenreOptions'

type Draft = { title: string; fromProject: string; language: BookLanguage; genre: Genre | '' }
const EMPTY: Draft = { title: '', fromProject: '', language: 'de', genre: '' }

/** Creates a series, empty or with an existing book as its first volume, and opens it. `quiet`: another open
 * form has the filled button; `onCreated`: it was created, but the author stays. */
export default function NewSeriesForm({ projects, quiet, onCreated, onBusy }: { projects: Project[]; quiet: boolean; onCreated: () => unknown; onBusy: (busy: boolean) => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { values, edit, busy, error, form } = useCreateForm(
    EMPTY,
    ({ title, fromProject, language, genre }) =>
      seriesApi.create(
        fromProject ? { title: title.trim(), from_project: fromProject } : { title: title.trim(), language, genre: genre || undefined },
      ),
    (series) => navigate(`/series/${encodeURIComponent(series.slug)}`),
    { reload: onCreated, comparable: (draft) => [draft.title.trim(), draft.fromProject, draft.genre] },
  )
  useEffect(() => onBusy(busy), [onBusy, busy])
  const { title, fromProject, language, genre } = values
  const standalone = projects.filter((p) => !p.series && !p.translation_of && p.genre)

  return (
    <section className="card">
      <h2>{t('home.new.series')}</h2>
      <p className="muted">{t('series.intro')}</p>
      <form {...form} className="inline-form">
        <input
          aria-label={t('series.title')}
          placeholder={t('series.titlePlaceholder')}
          value={title}
          onChange={(e) => edit({ title: e.target.value })}
          required
        />
        <select aria-label={t('series.fromProject')} value={fromProject} onChange={(e) => edit({ fromProject: e.target.value })}>
          <option value="">{t('series.emptySeries')}</option>
          {standalone.map((p) => (
            <option key={p.slug} value={p.slug}>
              {t('series.startWith', { title: p.title })}
            </option>
          ))}
        </select>
        {!fromProject && (
          <>
            <select aria-label={t('projects.bookLanguage')} value={language} onChange={(e) => edit({ language: e.target.value as BookLanguage })}>
              <option value="de">{t('bookLanguage.de')}</option>
              <option value="en">{t('bookLanguage.en')}</option>
            </select>
            <select aria-label={t('projects.genre')} value={genre} onChange={(e) => edit({ genre: e.target.value as Genre })} required>
              <option value="" disabled>
                {t('genre.choose')}
              </option>
              <GenreOptions />
            </select>
          </>
        )}
        <button type="submit" className={quiet ? 'secondary' : undefined} disabled={busy || !title.trim() || (!fromProject && !genre)}>
          {t('series.create')}
        </button>
      </form>
      <ErrorMessage error={error} />
    </section>
  )
}
