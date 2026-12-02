import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, THREAD_STATUSES, type PlotThread, type ThreadStatus } from '../outlineApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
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

export default function ThreadsCard({ slug, threads, reload }: { slug: string; threads: PlotThread[]; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<ThreadDraft>(emptyThread)
  const [editing, setEditing] = useState<{ id: number; draft: ThreadDraft } | null>(null)
  const { run: act, error } = useAction()

  // Runs an API call, reloads the list and then calls `onDone`; stops at the first error.
  async function run(action: () => Promise<unknown>, onDone?: () => void) {
    await act(async () => {
      await action()
      await reload()
      onDone?.()
    })
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    await run(() => outlineApi.createThread(slug, threadPayload(draft)), () => setDraft(emptyThread()))
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    await run(() => outlineApi.updateThread(slug, editing.id, threadPayload(editing.draft)), () => setEditing(null))
  }

  function startEdit(thread: PlotThread) {
    setEditing({
      id: thread.id,
      draft: {
        title: thread.title,
        description: thread.description,
        open: chapterText(thread.planned_open_chapter),
        resolve: chapterText(thread.planned_resolve_chapter),
      },
    })
  }

  return (
    <section className="card">
      <h3>{t('outline.threads')}</h3>
      <p className="muted">{t('outline.threadsIntro')}</p>
      <ErrorMessage error={error} />
      {threads.length === 0 ? (
        <p className="muted">{t('outline.noThreads')}</p>
      ) : (
        <ul className="entity-list">
          {threads.map((thread) => (
            <li key={thread.id} className={thread.proposed ? 'proposed' : ''}>
              {editing?.id === thread.id ? (
                <form className="stack" onSubmit={(e) => void saveEdit(e)}>
                  <ThreadForm
                    draft={editing.draft}
                    onChange={(patch) => setEditing({ ...editing, draft: { ...editing.draft, ...patch } })}
                  />
                  <div className="row">
                    <button type="submit" className="small">
                      {t('common.save')}
                    </button>
                    <button type="button" className="small secondary" onClick={() => setEditing(null)}>
                      {t('common.cancel')}
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  <div className="entity-head">
                    <strong>{thread.title}</strong>
                    <select
                      aria-label={t('outline.status')}
                      value={thread.status}
                      onChange={(e) =>
                        void run(() => outlineApi.updateThread(slug, thread.id, { status: e.target.value as ThreadStatus }))
                      }
                    >
                      {THREAD_STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {t(`threadStatus.${s}`)}
                        </option>
                      ))}
                    </select>
                    {thread.proposed && <span className="badge proposed">{t('bible.proposed')}</span>}
                  </div>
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
                  <div className="row">
                    {thread.proposed && (
                      <button
                        className="small"
                        onClick={() => void run(() => outlineApi.updateThread(slug, thread.id, { proposed: false }))}
                      >
                        {t('bible.confirm')}
                      </button>
                    )}
                    <button className="small secondary" onClick={() => startEdit(thread)}>
                      {t('common.edit')}
                    </button>
                    <button
                      className="small danger"
                      onClick={() => {
                        if (confirm(t('outline.confirmDelete', { name: thread.title })))
                          void run(() => outlineApi.deleteThread(slug, thread.id))
                      }}
                    >
                      {t('common.delete')}
                    </button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <form className="stack" onSubmit={(e) => void add(e)}>
        <ThreadForm draft={draft} onChange={(patch) => setDraft({ ...draft, ...patch })} />
        <div className="row">
          <button type="submit">{t('outline.addThread')}</button>
        </div>
      </form>
    </section>
  )
}
