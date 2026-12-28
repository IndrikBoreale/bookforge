import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { Project } from '../api'
import { projectsApi } from '../projectsApi'
import BookCover from '../components/BookCover'
import { ErrorMessage } from '../components/ErrorMessage'
import SeriesImportForm, { ImportProgress } from '../components/SeriesImportForm'
import { useAction, useApiData } from '../useApi'
import { useEditForm } from '../useEditForm'
import { useEdits } from '../useEdits'
import { useDiscardUnsavedInput, useUnsavedInput } from '../useUnsavedInput'
import { useFormat } from '../useFormat'
import { useAnchor } from '../useAnchor'
import { useLiveCosts } from '../costUpdates'
import Skeleton from '../components/ui/Skeleton'
import { seriesApi, type NoLongerSeen, type SeriesDetail, type VolumeInfo } from '../seriesApi'
import MissingVolumeRow from '../components/MissingVolumeRow'
import MovedVolumeNote from '../components/MovedVolumeNote'
import VolumeCost from '../components/VolumeCost'
import SeriesBible from '../components/SeriesBible'
import type { Page } from '../page'

const removeVolume = (series: string, volume: string) => async () => {
  await seriesApi.removeVolume(series, volume)
  return seriesApi.get(series)
}

function VolumeRow({
  series,
  volume,
  book,
  onUpdate,
  onMove,
  cost,
  note,
}: {
  series: SeriesDetail
  volume: VolumeInfo
  /** For the cover; missing until the projects are loaded. */
  book?: Project
  /** Runs the action and shows its result; rejects if it failed. */
  onUpdate: (action: () => Promise<SeriesDetail | null>) => Promise<void>
  /** Stores the new order of the volumes. */
  onMove: (volumes: string[]) => Promise<void>
  cost: ReactNode
  /** What its last move changed for the author. */
  note?: ReactNode
}) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  // Errors are shown by the page; `track` only marks this row as busy.
  const { run: track, busy: working } = useAction()
  // Claude may be writing the summary: it would replace one saved meanwhile
  const { values, edit, cancel, busy, form } = useEditForm(
    { summary: volume.summary },
    async ({ summary }) => {
      await onUpdate(() => seriesApi.setSummary(series.slug, volume.slug, summary))
      setEditing(false)
    },
    { busy: working },
  )
  const last = series.volumes.length

  async function run(action: () => Promise<SeriesDetail | null>) {
    await track(() => onUpdate(action))
  }

  function move(delta: number) {
    const order = [...series.volumes]
    const i = volume.number - 1
    ;[order[i], order[i + delta]] = [order[i + delta], order[i]]
    void track(() => onMove(order))
  }

  return (
    <li className="with-cover">
      {book && <BookCover project={book} />}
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
        {cost}
      </div>
      {editing ? (
        <form {...form} className="stack">
          <textarea
            rows={6}
            aria-label={t('series.editSummary')}
            value={values.summary}
            onChange={(e) => edit({ summary: e.target.value })}
          />
          <div className="row">
            <button type="submit" disabled={busy}>
              {t('common.save')}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                cancel()
                setEditing(false)
              }}
            >
              {t('common.cancel')}
            </button>
          </div>
        </form>
      ) : volume.summary ? (
        <blockquote className="preview">{volume.summary}</blockquote>
      ) : (
        <p className="muted">{t('series.noSummary')}</p>
      )}
      {volume.summary_outdated && <p className="hint warn">{t('series.summaryOutdated')}</p>}
      {volume.imported && <ImportProgress slug={volume.slug} onDone={() => void run(() => seriesApi.get(series.slug))} />}
      <div className="row">
        <button
          className="small"
          disabled={busy || volume.approved === 0}
          onClick={() => void run(() => seriesApi.generateSummary(series.slug, volume.slug))}
        >
          {working ? t('series.generating') : t('series.generateSummary')}
        </button>
        <button className="small secondary" onClick={() => setEditing(true)}>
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
            void run(removeVolume(series.slug, volume.slug))
          }}
        >
          {t('series.removeVolume')}
        </button>
      </div>
      {note}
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
  // Of the last move on this page
  const [moved, setMoved] = useState<{ series: string; volume: string; hidden: NoLongerSeen[] } | null>(null)
  if (moved && moved.series !== slug) setMoved(null)
  const seriesData = useApiData(() => seriesApi.get(slug), [slug])
  const series = seriesData.data
  const { values, dirty, edit, discard, stored } = useEdits({ description: series?.description ?? '' })
  const saveAction = useAction()
  const discardAll = useDiscardUnsavedInput()
  const projectsData = useApiData(() => projectsApi.listProjects(), [slug])
  const projects = projectsData.data ?? []
  const { data: loaded } = useLiveCosts(async () => ({ of: slug, costs: await seriesApi.costs(slug) }), [slug])
  // Never the costs of the series that was open before
  const costs = loaded?.of === slug ? loaded.costs : null
  const costAnchor = useAnchor('costs')
  const load = () => Promise.all([seriesData.reload(), projectsData.reload()])
  const { run: act, attempt, error: actionError } = useAction({ reload: load })
  const error = [actionError, saveAction.error, seriesData.error, projectsData.error]

  async function storeDescription() {
    seriesData.setData(await seriesApi.update(slug, values))
    stored(values)
  }

  useUnsavedInput({ dirty, busy: saveAction.busy, onSave: () => saveAction.attempt(storeDescription), onDiscard: discard })

  if (!series) return error.some(Boolean) ? <ErrorMessage error={error} /> : <Skeleton />

  const candidates = projects.filter(
    (p) =>
      !p.series &&
      !p.translation_of &&
      p.language === series.language &&
      (p.genre === null || p.genre === series.genre),
  )

  async function removeSeries(series: string) {
    // Which volumes are here may have changed since the page was loaded
    const { title, missing_volumes } = await seriesApi.get(series)
    // The others are here but cannot be opened: the answer to the deletion says what to do
    const missing = missing_volumes.filter((v) => !v.files_here)
    const question = [t('series.confirmDelete', { title })]
    const volumes = missing.map((v) => v.slug).join(', ')
    if (missing.length) question.push(t('series.confirmDeleteMissing', { count: missing.length, volumes }))
    if (!confirm(question.join('\n\n'))) return
    await seriesApi.remove(series)
    discardAll() // of the series that is gone
    navigate('/')
  }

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
                  <VolumeRow
                    key={name}
                    series={series}
                    volume={volume}
                    book={projects.find((p) => p.slug === name)}
                    onUpdate={updateVolume}
                    onMove={(volumes) => moveVolume(name, volumes)}
                    cost={cost}
                    note={moved?.volume === name && <MovedVolumeNote series={series} hidden={moved.hidden} onClose={() => setMoved(null)} />}
                  />
                )
              const missing = series.missing_volumes.find((v) => v.slug === name)
              return missing && <MissingVolumeRow key={name} volume={missing} cost={cost} onRemove={() => updateVolume(removeVolume(series.slug, name))} />
            })}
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
          <textarea rows={3} value={values.description} onChange={(e) => edit({ description: e.target.value })} />
        </label>
        <div className="row">
          <button disabled={saveAction.busy} onClick={() => void saveAction.run(storeDescription)}>
            {t('common.save')}
          </button>
          <button
            className="danger"
            onClick={() => void act(() => removeSeries(series.slug))}
          >
            {t('series.delete')}
          </button>
        </div>
      </section>
    </main>
  )
}
