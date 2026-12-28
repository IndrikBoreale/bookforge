import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { seriesApi, type SeriesDetail, type VolumeInfo } from '../seriesApi'
import { useAction } from '../useApi'
import { useEditForm } from '../useEditForm'
import BookCover from './BookCover'
import { ImportProgress } from './SeriesImportForm'

/** A volume of the series that is on this computer. */
export default function SeriesVolumeRow({
  series,
  volume,
  book,
  onUpdate,
  onMove,
  onRemove,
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
  onRemove: () => Promise<void>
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
            void track(onRemove)
          }}
        >
          {t('series.removeVolume')}
        </button>
      </div>
      {note}
    </li>
  )
}
