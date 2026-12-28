import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { Project } from '../api'
import { seriesApi, type SeriesDetail } from '../seriesApi'
import SeriesImportForm from './SeriesImportForm'

type Props = {
  series: SeriesDetail
  projects: Project[]
  /** Runs an action and loads the page again; the page shows an error. */
  act: (action: () => Promise<void>) => Promise<unknown>
  onImported: () => unknown
}

/** Below the volumes: start the next one, add an existing book or import a finished one. */
export default function SeriesAddVolume({ series, projects, act, onImported }: Props) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [addSlug, setAddSlug] = useState('')
  const [nextTitle, setNextTitle] = useState('')
  const candidates = projects.filter(
    (p) =>
      !p.series &&
      !p.translation_of &&
      p.language === series.language &&
      (p.genre === null || p.genre === series.genre),
  )

  return (
    <>
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault()
          void act(async () => {
            const project = await seriesApi.nextVolume(series.slug, nextTitle.trim())
            navigate(`/projects/${encodeURIComponent(project.slug)}`)
          })
        }}
      >
        <input
          aria-label={t('series.nextVolumeTitle')}
          placeholder={t('series.nextVolumeTitle')}
          value={nextTitle}
          onChange={(e) => setNextTitle(e.target.value)}
          required
        />
        <button type="submit" disabled={!nextTitle.trim()}>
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
            disabled={!addSlug}
            onClick={() =>
              void act(async () => {
                await seriesApi.addVolume(series.slug, addSlug)
                setAddSlug('')
              })
            }
          >
            {t('series.addExisting')}
          </button>
        </div>
      )}
      <SeriesImportForm series={series.slug} onImported={() => void onImported()} />
    </>
  )
}
