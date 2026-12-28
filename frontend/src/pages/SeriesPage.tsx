import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { projectsApi } from '../projectsApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { useAnchor } from '../useAnchor'
import { useLiveCosts } from '../costUpdates'
import Skeleton from '../components/ui/Skeleton'
import { seriesApi, type NoLongerSeen, type SeriesDetail } from '../seriesApi'
import MissingVolumeRow from '../components/MissingVolumeRow'
import MovedVolumeNote from '../components/MovedVolumeNote'
import VolumeCost from '../components/VolumeCost'
import SeriesAddVolume from '../components/SeriesAddVolume'
import SeriesBible from '../components/SeriesBible'
import SeriesSettings from '../components/SeriesSettings'
import SeriesVolumeRow from '../components/SeriesVolumeRow'
import type { Page } from '../page'

const removeVolume = (series: string, volume: string) => async () => {
  await seriesApi.removeVolume(series, volume)
  return seriesApi.get(series)
}

export const page: Page = { path: '/series/:slug' }

export default function SeriesPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const fmt = useFormat()
  // Of the last move on this page
  const [moved, setMoved] = useState<{ series: string; volume: string; hidden: NoLongerSeen[] } | null>(null)
  if (moved && moved.series !== slug) setMoved(null)
  const seriesData = useApiData(() => seriesApi.get(slug), [slug])
  const series = seriesData.data
  const saveAction = useAction()
  const projectsData = useApiData(() => projectsApi.listProjects(), [slug])
  const projects = projectsData.data ?? []
  const { data: loaded } = useLiveCosts(async () => ({ of: slug, costs: await seriesApi.costs(slug) }), [slug])
  // Never the costs of the series that was open before
  const costs = loaded?.of === slug ? loaded.costs : null
  const costAnchor = useAnchor('costs')
  const load = () => Promise.all([seriesData.reload(), projectsData.reload()])
  const { run: act, attempt, error: actionError } = useAction({ reload: load })
  const error = [actionError, saveAction.error, seriesData.error, projectsData.error]

  if (!series) return error.some(Boolean) ? <ErrorMessage error={error} /> : <Skeleton />

  async function updateVolume(action: () => Promise<SeriesDetail | null>) {
    const updated = await attempt(action)
    if (!updated) return
    seriesData.setData(updated)
    if (moved && !updated.volumes.includes(moved.volume)) setMoved(null)
  }

  async function moveVolume(volume: string, volumes: string[]) {
    const updated = await attempt(() => seriesApi.update(slug, { volumes }))
    seriesData.setData(updated)
    setMoved({ series: slug, volume, hidden: updated.no_longer_seen })
  }

  return (
    <main>
      <h2 className="project-title">{series.title}</h2>
      <p className="muted">
        {t('series.label')} · {t(`genre.${series.genre}`)} · {t(`bookLanguage.${series.language}`)}
      </p>
      <ErrorMessage error={error} />

      <section className="card">
        <h2>{t('series.volumesHeading')}</h2>
        <p className="muted">{t('series.volumesIntro')}</p>
        {series.volume_info.length > 0 && (
          <p className="row">
            <span className="meter" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(series.progress * 100)}>
              <span style={{ width: `${series.progress * 100}%` }} />
            </span>
            <span className="muted">
              {t('series.progress', {
                percent: fmt.percent(series.progress),
                finished: series.volume_info.filter((v) => v.finished).length,
                total: series.volume_info.length,
              })}
            </span>
          </p>
        )}
        <p {...costAnchor}>
          {t('series.costTotal')} <strong>{costs ? fmt.money(costs.cost_usd) : '–'}</strong>
        </p>
        {series.volumes.length === 0 ? (
          <p className="muted">{t('series.noVolumes')}</p>
        ) : (
          <ul className="library-list">
            {series.volumes.map((name) => {
              const cost = <VolumeCost costs={costs} volume={name} />
              const volume = series.volume_info.find((v) => v.slug === name)
              if (volume)
                return (
                  <SeriesVolumeRow
                    key={name}
                    series={series}
                    volume={volume}
                    book={projects.find((p) => p.slug === name)}
                    onUpdate={updateVolume}
                    onMove={(volumes) => moveVolume(name, volumes)}
                    onRemove={() => updateVolume(removeVolume(series.slug, name))}
                    cost={cost}
                    note={moved?.volume === name && <MovedVolumeNote series={series} hidden={moved.hidden} onClose={() => setMoved(null)} />}
                  />
                )
              const missing = series.missing_volumes.find((v) => v.slug === name)
              return missing && <MissingVolumeRow key={name} volume={missing} cost={cost} onRemove={() => updateVolume(removeVolume(series.slug, name))} />
            })}
          </ul>
        )}
        <SeriesAddVolume series={series} projects={projects} act={act} onImported={load} />
      </section>

      <SeriesBible series={series} />

      <SeriesSettings key={series.slug} series={series} act={act} saveAction={saveAction} onSaved={seriesData.setData} />
    </main>
  )
}
