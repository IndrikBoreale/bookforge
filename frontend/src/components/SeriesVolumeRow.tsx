import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, BookOpenText, EllipsisVertical, Unlink } from 'lucide-react'
import type { Project } from '../api'
import { seriesApi, type SeriesDetail, type VolumeInfo } from '../seriesApi'
import { useAction } from '../useApi'
import { useEditForm } from '../useEditForm'
import BookCover from './BookCover'
import { ImportProgress } from './SeriesImportForm'
import Menu from './ui/Menu'

/** A volume of the series: cover, title, state and cost; recap, order and removing are in its menu. */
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
  const [recap, setRecap] = useState(false)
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

  function remove() {
    if (confirm(t('series.confirmRemoveVolume', { title: volume.title }))) void track(onRemove)
  }

  return (
    <li className="volume-row">
      {book ? <BookCover project={book} /> : <span className="book-cover" />}
      <div className="volume-main">
        <span className="muted">{t('series.volumeNumber', { number: volume.number })}</span>
        <Link to={`/projects/${encodeURIComponent(volume.slug)}`}>{volume.title}</Link>
        <span className="muted">
          {volume.finished ? t('series.finished') : t('series.chapterCount', { approved: volume.approved, total: volume.chapters })}
        </span>
        {volume.overrides.length > 0 && (
          <span className="badge">
            {t('series.overrides', { fields: volume.overrides.map((f) => t(`series.field.${f}`)).join(', ') })}
          </span>
        )}
      </div>
      {cost}
      <Menu
        label={t('series.volumeMenu', { number: volume.number, title: volume.title })}
        className="ghost icon-button"
        items={[
          { key: 'recap', label: t('series.recap'), icon: BookOpenText, onSelect: () => setRecap(true), disabled: recap },
          { key: 'up', label: t('series.moveUp'), icon: ArrowUp, onSelect: () => move(-1), disabled: busy || volume.number === 1 },
          { key: 'down', label: t('series.moveDown'), icon: ArrowDown, onSelect: () => move(1), disabled: busy || volume.number === last },
          { key: 'remove', label: t('series.removeVolume'), icon: Unlink, onSelect: remove, disabled: busy, danger: true },
        ]}
      >
        <EllipsisVertical size={18} aria-hidden />
      </Menu>
      <div className="volume-more">
        {volume.summary_outdated && <p className="hint warn">{t('series.summaryOutdated')}</p>}
        {recap && (
          <section className="stack" aria-label={t('series.recapOf', { title: volume.title })}>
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
            <div className="row">
              <button
                className="small secondary"
                disabled={busy || volume.approved === 0}
                onClick={() => void run(() => seriesApi.generateSummary(series.slug, volume.slug))}
              >
                {working ? t('series.generating') : t('series.generateSummary')}
              </button>
              {/* Typed text is never hidden: while it is open, only "Save" and "Cancel" close it */}
              {!editing && (
                <>
                  <button className="small secondary" onClick={() => setEditing(true)}>
                    {t('series.editSummary')}
                  </button>
                  <button className="small ghost" onClick={() => setRecap(false)}>
                    {t('series.closeRecap')}
                  </button>
                </>
              )}
            </div>
          </section>
        )}
        {volume.imported && <ImportProgress review slug={volume.slug} onDone={() => void run(() => seriesApi.get(series.slug))} />}
        {note}
      </div>
    </li>
  )
}
