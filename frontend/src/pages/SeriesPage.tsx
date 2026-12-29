import { useLayoutEffect, useRef, useState } from 'react'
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
import SeriesAddVolume from '../components/SeriesAddVolume'
import SeriesBible from '../components/SeriesBible'
import SeriesSettings from '../components/SeriesSettings'
import SeriesVolumeRow from '../components/SeriesVolumeRow'
import VolumeCost from '../components/VolumeCost'
import type { Page } from '../page'
import '../styles/series.css'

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
  const projectsData = useApiData(() => projectsApi.listProjects(), [slug])
  const projects = projectsData.data ?? []
  const { data: loaded } = useLiveCosts(async () => ({ of: slug, costs: await seriesApi.costs(slug) }), [slug])
  // Never the costs of the series that was open before, nor its volumes and texts
  const costs = loaded?.of === slug ? loaded.costs : null
  const series = seriesData.data?.slug === slug ? seriesData.data : null
  const current = useRef(slug)
  useLayoutEffect(() => {
    current.current = slug
  })
  /** The answer to a change; it may come after the author has opened another series. */
  const show = (updated: SeriesDetail) => {
    if (updated.slug === current.current) seriesData.setData(updated)
  }
  const costAnchor = useAnchor('costs')
  const load = () => Promise.all([seriesData.reload(), projectsData.reload()])
  const { attempt, error: actionError } = useAction({ reload: load })
  const error = [actionError, seriesData.error, projectsData.error]

  if (!series) return error.some(Boolean) ? <ErrorMessage error={error} /> : <Skeleton />

  async function updateVolume(action: () => Promise<SeriesDetail | null>) {
    const updated = await attempt(action)
    if (!updated) return
    show(updated)
    if (moved && !updated.volumes.includes(moved.volume)) setMoved(null)
  }

  async function moveVolume(volume: string, volumes: string[]) {
    const updated = await attempt(() => seriesApi.update(slug, { volumes }))
    show(updated)
    setMoved({ series: slug, volume, hidden: updated.no_longer_seen })
  }

  return (
    <main key={slug}>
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
          <ul className="volume-list">
            {series.volumes.map((name) => {
              const cost = <VolumeCost costs={costs} volume={name} />
              const remove = () => updateVolume(removeVolume(slug, name))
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
                    onRemove={remove}
                    cost={cost}
                    note={moved?.volume === name && <MovedVolumeNote series={series} hidden={moved.hidden} onClose={() => setMoved(null)} />}
                  />
                )
              const missing = series.missing_volumes.find((v) => v.slug === name)
              return missing && <MissingVolumeRow key={name} volume={missing} language={series.language} cost={cost} onRemove={remove} />
            })}
          </ul>
        )}
        <SeriesAddVolume series={series} projects={projects} onAdded={load} />
      </section>

      <SeriesBible series={series} />
      <SeriesSettings series={series} onSaved={show} />
    </main>
  )
}
