import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { projectsApi } from '../projectsApi'
import { ErrorMessage } from '../components/ErrorMessage'
import SeriesImportForm, { ImportProgress } from '../components/SeriesImportForm'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import Skeleton from '../components/ui/Skeleton'
import { seriesApi, type SeriesDetail, type VolumeInfo } from '../seriesApi'
import SeriesBible from '../components/SeriesBible'
import type { Page } from '../page'

function VolumeRow({
  series,
  volume,
  onUpdate,
}: {
  series: SeriesDetail
  volume: VolumeInfo
  onUpdate: (action: () => Promise<SeriesDetail | null>) => Promise<void>
}) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const [summary, setSummary] = useState(volume.summary)
  // Errors are shown by the page; `track` only marks this row as busy.
  const { run: track, busy } = useAction()
  const last = series.volumes.length

  async function run(action: () => Promise<SeriesDetail | null>) {
    await track(() => onUpdate(action))
  }

  function move(delta: number) {
    const order = [...series.volumes]
    const i = volume.number - 1
    ;[order[i], order[i + delta]] = [order[i + delta], order[i]]
    void run(() => seriesApi.update(series.slug, { volumes: order }))
  }

  return (
    <li>
      <div className="library-head">
        <span className="badge">{t('series.volumeNumber', { number: volume.number })}</span>
        <Link to={`/projects/${encodeURIComponent(volume.slug)}`}>{volume.title}</Link>
        {volume.finished ? (
          <span className="badge">{t('series.finished')}</span>
        ) : (
          <span className="muted">
            {t('series.chapterCount', { approved: volume.approved, total: volume.chapters })}
          </span>
        )}
        {volume.overrides.length > 0 && (
          <span className="badge">
            {t('series.overrides', {
              fields: volume.overrides.map((f) => t(`series.field.${f}`)).join(', '),
            })}
          </span>
        )}
      </div>
      {editing ? (
        <div className="stack">
          <textarea rows={6} value={summary} onChange={(e) => setSummary(e.target.value)} />
          <div className="row">
            <button
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const s = await seriesApi.setSummary(series.slug, volume.slug, summary)
                  setEditing(false)
                  return s
                })
              }
            >
              {t('common.save')}
            </button>
            <button className="secondary" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </button>
          </div>
        </div>
      ) : volume.summary ? (
        <blockquote className="preview">{volume.summary}</blockquote>
      ) : (
        <p className="muted">{t('series.noSummary')}</p>
      )}
      {volume.summary_outdated && <p className="hint">{t('series.summaryOutdated')}</p>}
      {volume.imported && <ImportProgress slug={volume.slug} onDone={() => void run(() => seriesApi.get(series.slug))} />}
      <div className="row">
        <button
          className="small"
          disabled={busy || volume.approved === 0}
          onClick={() => void run(() => seriesApi.generateSummary(series.slug, volume.slug))}
        >
          {busy ? t('series.generating') : t('series.generateSummary')}
        </button>
        <button
          className="small secondary"
          onClick={() => {
            setSummary(volume.summary)
            setEditing(true)
          }}
        >
          {t('series.editSummary')}
        </button>
        <button className="small secondary" disabled={busy || volume.number === 1} onClick={() => move(-1)}>
          ↑
        </button>
        <button className="small secondary" disabled={busy || volume.number === last} onClick={() => move(1)}>
          ↓
        </button>
        <button
          className="small danger"
          disabled={busy}
          onClick={() => {
            if (!confirm(t('series.confirmRemoveVolume', { title: volume.title }))) return
            void run(async () => {
              await seriesApi.removeVolume(series.slug, volume.slug)
              return seriesApi.get(series.slug)
            })
          }}
        >
          {t('series.removeVolume')}
        </button>
      </div>
    </li>
  )
}

export const page: Page = { path: '/series/:slug' }

export default function SeriesPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const fmt = useFormat()
  const navigate = useNavigate()
  const [addSlug, setAddSlug] = useState('')
  const [nextTitle, setNextTitle] = useState('')
  const [description, setDescription] = useState('')
  const seriesData = useApiData(
    () =>
      seriesApi.get(slug).then((s) => {
        setDescription(s.description)
        return s
      }),
    [slug],
  )
  const series = seriesData.data
  const projectsData = useApiData(() => projectsApi.listProjects(), [slug])
  const projects = projectsData.data ?? []
  const load = () => Promise.all([seriesData.reload(), projectsData.reload()])
  const { run: act, error: actionError } = useAction({ reload: load })
  const error = [actionError, seriesData.error, projectsData.error]

  if (!series) return error.some(Boolean) ? <ErrorMessage error={error} /> : <Skeleton />

  const candidates = projects.filter(
    (p) =>
      !p.series &&
      !p.translation_of &&
      p.language === series.language &&
      (p.genre === null || p.genre === series.genre),
  )

  async function updateVolume(action: () => Promise<SeriesDetail | null>) {
    const updated = await act(action)
    if (updated) seriesData.setData(updated)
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
        {series.volume_info.length === 0 ? (
          <p className="muted">{t('series.noVolumes')}</p>
        ) : (
          <ul className="library-list">
            {series.volume_info.map((volume) => (
              <VolumeRow
                key={volume.slug}
                series={series}
                volume={volume}
                onUpdate={updateVolume}
              />
            ))}
          </ul>
        )}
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
        <SeriesImportForm series={series.slug} onImported={() => void load()} />
      </section>

      <SeriesBible series={series} />

      <section className="card stack">
        <h2>{t('series.settingsHeading')}</h2>
        <p className="muted">{t('series.settingsIntro')}</p>
        <label>
          {t('series.description')}
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <div className="row">
          <button onClick={() => void act(() => seriesApi.update(series.slug, { description }))}>
            {t('common.save')}
          </button>
          <button
            className="danger"
            onClick={() => {
              if (!confirm(t('series.confirmDelete', { title: series.title }))) return
              void act(async () => {
                await seriesApi.remove(series.slug)
                navigate('/')
              })
            }}
          >
            {t('series.delete')}
          </button>
        </div>
      </section>
    </main>
  )
}
