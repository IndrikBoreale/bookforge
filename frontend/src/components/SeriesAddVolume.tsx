import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { Project } from '../api'
import { seriesApi, type SeriesDetail } from '../seriesApi'
import { useAction } from '../useApi'
import { useCreateForm } from '../useCreateForm'
import { ErrorMessage } from './ErrorMessage'
import SeriesImportForm from './SeriesImportForm'

/** Below the volumes: start the next one, add an existing book or import a finished one. */
export default function SeriesAddVolume({ series, projects, onAdded }: { series: SeriesDetail; projects: Project[]; onAdded: () => unknown }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [addSlug, setAddSlug] = useState('')
  const add = useAction({ reload: onAdded })
  const next = useCreateForm(
    { title: '' },
    ({ title }) => seriesApi.nextVolume(series.slug, title.trim()),
    (project) => navigate(`/projects/${encodeURIComponent(project.slug)}`),
    { reload: onAdded, comparable: ({ title }) => title.trim() },
  )
  const candidates = projects.filter(
    (p) => !p.series && !p.translation_of && p.language === series.language && (p.genre === null || p.genre === series.genre),
  )

  return (
    <>
      <form {...next.form} className="inline-form">
        <input
          aria-label={t('series.nextVolumeTitle')}
          placeholder={t('series.nextVolumeTitle')}
          value={next.values.title}
          onChange={(e) => next.edit({ title: e.target.value })}
          required
        />
        <button type="submit" disabled={next.busy || !next.values.title.trim()}>
          {series.volumes.length ? t('series.nextVolume') : t('series.firstVolumeNew')}
        </button>
      </form>
      {candidates.length > 0 && (
        <div className="inline-form">
          <select aria-label={t('series.addExisting')} value={addSlug} onChange={(e) => setAddSlug(e.target.value)}>
            <option value="">{t('series.chooseProject')}</option>
            {candidates.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.title}
              </option>
            ))}
          </select>
          <button
            className="secondary"
            disabled={add.busy || !addSlug}
            onClick={() =>
              void add.run(async () => {
                await seriesApi.addVolume(series.slug, addSlug)
                setAddSlug('')
              })
            }
          >
            {t('series.addExisting')}
          </button>
        </div>
      )}
      <ErrorMessage error={[next.error, add.error]} />
      <SeriesImportForm series={series.slug} onImported={() => void onAdded()} />
    </>
  )
}
