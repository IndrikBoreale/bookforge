import { useTranslation } from 'react-i18next'
import { outlineApi, THREAD_STATUSES, type PlotThread, type ThreadStatus } from '../outlineApi'
import { useCrudList } from '../useCrudList'
import EditableList from './EditableList'
import { chapterText, chapterValue } from './outlineChapters'
import { ChapterField } from './outlineFields'

type ThreadDraft = { title: string; description: string; open: string; resolve: string }

const emptyThread = (): ThreadDraft => ({ title: '', description: '', open: '', resolve: '' })

function ThreadForm({
  draft,
  onChange,
}: {
  draft: ThreadDraft
  onChange: (patch: Partial<ThreadDraft>) => void
}) {
  const { t } = useTranslation()
  return (
    <>
      <div className="row">
        <label>
          {t('outline.title')}
          <input value={draft.title} onChange={(e) => onChange({ title: e.target.value })} required />
        </label>
        <label className="grow">
          {t('outline.description')}
          <input value={draft.description} onChange={(e) => onChange({ description: e.target.value })} />
        </label>
      </div>
      <div className="row">
        <ChapterField label={t('outline.openChapter')} value={draft.open} onChange={(open) => onChange({ open })} />
        <ChapterField
          label={t('outline.resolveChapter')}
          value={draft.resolve}
          onChange={(resolve) => onChange({ resolve })}
        />
      </div>
    </>
  )
}

const threadPayload = (d: ThreadDraft) => ({
  title: d.title.trim(),
  description: d.description,
  planned_open_chapter: chapterValue(d.open),
  planned_resolve_chapter: chapterValue(d.resolve),
})

const threadDraft = (thread: PlotThread): ThreadDraft => ({
  title: thread.title,
  description: thread.description,
  open: chapterText(thread.planned_open_chapter),
  resolve: chapterText(thread.planned_resolve_chapter),
})

export default function ThreadsCard({ slug, threads, reload }: { slug: string; threads: PlotThread[]; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const list = useCrudList<PlotThread, ThreadDraft, Partial<PlotThread>>({
    create: (data) => outlineApi.createThread(slug, data),
    update: (id, data) => outlineApi.updateThread(slug, id, data),
    remove: (id) => outlineApi.deleteThread(slug, id),
    emptyDraft: emptyThread,
    toDraft: threadDraft,
    toPayload: threadPayload,
    reload,
  })

  return (
    <section className="card">
      <h3>{t('outline.threads')}</h3>
      <p className="muted">{t('outline.threadsIntro')}</p>
      <EditableList
        items={threads}
        list={list}
        name={(thread) => thread.title}
        head={(thread) => (
          <select
            aria-label={t('outline.status')}
            value={thread.status}
            onChange={(e) => list.patch(thread, { status: e.target.value as ThreadStatus })}
          >
            {THREAD_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`threadStatus.${s}`)}
              </option>
            ))}
          </select>
        )}
        body={(thread) => (
          <>
            {thread.description && <p>{thread.description}</p>}
            <p className="muted">
              {t('outline.openPlan', {
                chapter: thread.planned_open_chapter ?? t('outline.flexible'),
              })}
              {' · '}
              {t('outline.resolvePlan', {
                chapter: thread.planned_resolve_chapter ?? t('outline.flexible'),
              })}
            </p>
            {thread.events.length > 0 && (
              <ul className="muted">
                {thread.events.map((ev, i) => (
                  <li key={i}>
                    {t('chapters.label', { number: ev.chapter })}: {t(`threadStatus.${ev.kind}`)}
                    {ev.note && ` – ${ev.note}`}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        form={(draft, onChange) => <ThreadForm draft={draft} onChange={onChange} />}
        confirm={(thread) => list.patch(thread, { proposed: false })}
        empty={t('outline.noThreads')}
        addLabel={t('outline.addThread')}
        deleteKey="outline.confirmDelete"
      />
    </section>
  )
}
