import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  SETUP_STATUSES,
  THREAD_STATUSES,
  type DeriveResult,
  type OutlineEntryInput,
  type PlotThread,
  type Setup,
  type SetupStatus,
  type ThreadStatus,
} from '../api'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'

const emptyEntry = (): OutlineEntryInput => ({ title: '', goal: '', events: '', pov: '', notes: '' })

const chapterValue = (value: string) => (value ? Number(value) : null)

function OutlineEditor({ slug, onGenerated }: { slug: string; onGenerated: () => Promise<void> }) {
  const { t } = useTranslation()
  const [entries, setEntries] = useState<OutlineEntryInput[]>([])
  const [target, setTarget] = useState<number | null>(null)
  const [instructions, setInstructions] = useState('')
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState<'save' | 'generate' | null>(null)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const load = useCallback(
    () =>
      api
        .getOutline(slug)
        .then((o) => {
          setEntries(o.entries.map(({ title, goal, events, pov, notes }) => ({ title, goal, events, pov, notes })))
          setTarget(o.target_chapters)
          setDirty(false)
        })
        .catch(setError),
    [slug],
  )
  useEffect(() => {
    void load()
  }, [load])

  function change(index: number, patch: Partial<OutlineEntryInput>) {
    setEntries(entries.map((e, i) => (i === index ? { ...e, ...patch } : e)))
    setDirty(true)
    setSaved(false)
  }

  function move(index: number, delta: number) {
    const next = [...entries]
    const [item] = next.splice(index, 1)
    next.splice(index + delta, 0, item)
    setEntries(next)
    setDirty(true)
  }

  function remove(index: number) {
    setEntries(entries.filter((_, i) => i !== index))
    setDirty(true)
  }

  function insert(index: number) {
    const next = [...entries]
    next.splice(index, 0, emptyEntry())
    setEntries(next)
    setDirty(true)
  }

  async function save() {
    setBusy('save')
    setError(null)
    try {
      await api.saveOutline(slug, entries, target)
      await load()
      setSaved(true)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  async function generate() {
    if (entries.length > 0 && !confirm(t('outline.confirmGenerate'))) return
    setBusy('generate')
    setError(null)
    try {
      await api.generateOutline(slug, target, instructions)
      await load()
      await onGenerated()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="card">
      <h3>{t('outline.heading')}</h3>
      <p className="muted">{t('outline.intro')}</p>
      <ScriptGateHint slug={slug} />
      <div className="stack">
        <div className="row">
          <label>
            {t('outline.targetChapters')}
            <input
              type="number"
              min={1}
              max={200}
              placeholder={t('outline.targetAuto')}
              value={target ?? ''}
              onChange={(e) => {
                setTarget(chapterValue(e.target.value))
                setDirty(true)
              }}
            />
          </label>
          <label className="grow">
            {t('outline.instructions')}
            <input
              value={instructions}
              placeholder={t('outline.instructionsPlaceholder')}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </label>
          <button disabled={!!busy} onClick={() => void generate()}>
            {busy === 'generate' ? t('outline.generating') : t('outline.generate')}
          </button>
        </div>
        <ErrorMessage error={error} />
        {entries.length === 0 && <p className="muted">{t('outline.empty')}</p>}
        <ol className="outline-list">
          {entries.map((entry, i) => (
            <li key={i} className="card">
              <div className="row spread">
                <strong>{t('chapters.label', { number: i + 1 })}</strong>
                <div className="row">
                  <button className="small secondary" disabled={i === 0} onClick={() => move(i, -1)} aria-label={t('outline.up')}>
                    ↑
                  </button>
                  <button
                    className="small secondary"
                    disabled={i === entries.length - 1}
                    onClick={() => move(i, 1)}
                    aria-label={t('outline.down')}
                  >
                    ↓
                  </button>
                  <button className="small secondary" onClick={() => insert(i + 1)}>
                    {t('outline.insertAfter')}
                  </button>
                  <button className="small danger" onClick={() => remove(i)}>
                    {t('common.delete')}
                  </button>
                </div>
              </div>
              <div className="row">
                <label className="grow">
                  {t('outline.title')}
                  <input value={entry.title} onChange={(e) => change(i, { title: e.target.value })} />
                </label>
                <label>
                  {t('outline.pov')}
                  <input value={entry.pov} onChange={(e) => change(i, { pov: e.target.value })} />
                </label>
              </div>
              <label>
                {t('outline.goal')}
                <textarea rows={2} value={entry.goal} onChange={(e) => change(i, { goal: e.target.value })} />
              </label>
              <label>
                {t('outline.events')}
                <textarea rows={3} value={entry.events} onChange={(e) => change(i, { events: e.target.value })} />
              </label>
              <label>
                {t('outline.notes')}
                <textarea rows={1} value={entry.notes} onChange={(e) => change(i, { notes: e.target.value })} />
              </label>
            </li>
          ))}
        </ol>
        <div className="row">
          <button className="secondary" onClick={() => insert(entries.length)}>
            {t('outline.add')}
          </button>
          <button disabled={!!busy || !dirty} onClick={() => void save()}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="good">{t('outline.saved')}</span>}
        </div>
      </div>
    </section>
  )
}
type ThreadDraft = { title: string; description: string; open: string; resolve: string }
type SetupDraft = { description: string; payoff: string; planted: string; payoffChapter: string; threadId: string }

const chapterText = (value: number | null) => (value ? String(value) : '')
const emptyThread = (): ThreadDraft => ({ title: '', description: '', open: '', resolve: '' })
const emptySetup = (): SetupDraft => ({ description: '', payoff: '', planted: '', payoffChapter: '', threadId: '' })

/** Chapter number input; empty means "flexible" (Claude places it where it fits). */
function ChapterField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const { t } = useTranslation()
  return (
    <label>
      {label}
      <input
        type="number"
        min={1}
        max={200}
        placeholder={t('outline.flexible')}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}

function DeriveCard({ slug, reload }: { slug: string; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [instructions, setInstructions] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<DeriveResult | null>(null)
  const [error, setError] = useState<unknown>(null)

  async function derive() {
    if (!confirm(t('outline.confirmDerive'))) return
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      setResult(await api.derivePlan(slug, instructions))
      await reload()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h3>{t('outline.deriveHeading')}</h3>
      <p className="muted">{t('outline.deriveIntro')}</p>
      <ScriptGateHint slug={slug} />
      <div className="row">
        <label className="grow">
          {t('outline.instructions')}
          <input
            value={instructions}
            placeholder={t('outline.deriveInstructionsPlaceholder')}
            onChange={(e) => setInstructions(e.target.value)}
          />
        </label>
        <button disabled={busy} onClick={() => void derive()}>
          {busy ? t('outline.deriving') : t('outline.derive')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {result && (
        <p className="good" role="status">
          {t('outline.derived', { threads: result.new_threads, setups: result.new_setups })}
        </p>
      )}
    </section>
  )
}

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

function ThreadsCard({ slug, threads, reload }: { slug: string; threads: PlotThread[]; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<ThreadDraft>(emptyThread)
  const [editing, setEditing] = useState<{ id: number; draft: ThreadDraft } | null>(null)
  const [error, setError] = useState<unknown>(null)

  async function run(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await reload()
      return true
    } catch (err) {
      setError(err)
      return false
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    if (await run(() => api.createThread(slug, threadPayload(draft)))) setDraft(emptyThread())
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    if (await run(() => api.updateThread(slug, editing.id, threadPayload(editing.draft)))) setEditing(null)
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
                        void run(() => api.updateThread(slug, thread.id, { status: e.target.value as ThreadStatus }))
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
                        onClick={() => void run(() => api.updateThread(slug, thread.id, { proposed: false }))}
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
                          void run(() => api.deleteThread(slug, thread.id))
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

function SetupForm({
  draft,
  threads,
  onChange,
}: {
  draft: SetupDraft
  threads: PlotThread[]
  onChange: (patch: Partial<SetupDraft>) => void
}) {
  const { t } = useTranslation()
  return (
    <>
      <div className="row">
        <label className="grow">
          {t('outline.setupDescription')}
          <input value={draft.description} onChange={(e) => onChange({ description: e.target.value })} required />
        </label>
        <label className="grow">
          {t('outline.payoff')}
          <input value={draft.payoff} onChange={(e) => onChange({ payoff: e.target.value })} />
        </label>
      </div>
      <div className="row">
        <ChapterField
          label={t('outline.plantedChapter')}
          value={draft.planted}
          onChange={(planted) => onChange({ planted })}
        />
        <ChapterField
          label={t('outline.payoffChapter')}
          value={draft.payoffChapter}
          onChange={(payoffChapter) => onChange({ payoffChapter })}
        />
        {threads.length > 0 && (
          <label>
            {t('outline.thread')}
            <select value={draft.threadId} onChange={(e) => onChange({ threadId: e.target.value })}>
              <option value="">{t('outline.noThread')}</option>
              {threads.map((th) => (
                <option key={th.id} value={th.id}>
                  {th.title}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </>
  )
}

const setupPayload = (d: SetupDraft) => ({
  description: d.description.trim(),
  payoff: d.payoff,
  planted_chapter: chapterValue(d.planted),
  payoff_chapter: chapterValue(d.payoffChapter),
  thread_id: d.threadId ? Number(d.threadId) : null,
})

function SetupsCard({
  slug,
  setups,
  threads,
  reload,
}: {
  slug: string
  setups: Setup[]
  threads: PlotThread[]
  reload: () => Promise<void>
}) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState<SetupDraft>(emptySetup)
  const [editing, setEditing] = useState<{ id: number; draft: SetupDraft } | null>(null)
  const [error, setError] = useState<unknown>(null)

  async function run(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await reload()
      return true
    } catch (err) {
      setError(err)
      return false
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    if (await run(() => api.createSetup(slug, setupPayload(draft)))) setDraft(emptySetup())
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    if (await run(() => api.updateSetup(slug, editing.id, setupPayload(editing.draft)))) setEditing(null)
  }

  function startEdit(setup: Setup) {
    setEditing({
      id: setup.id,
      draft: {
        description: setup.description,
        payoff: setup.payoff,
        planted: chapterText(setup.planted_chapter),
        payoffChapter: chapterText(setup.payoff_chapter),
        threadId: setup.thread_id ? String(setup.thread_id) : '',
      },
    })
  }

  const threadTitle = (id: number | null) => threads.find((th) => th.id === id)?.title

  return (
    <section className="card">
      <h3>{t('outline.setups')}</h3>
      <p className="muted">{t('outline.setupsIntro')}</p>
      <ErrorMessage error={error} />
      {setups.length === 0 ? (
        <p className="muted">{t('outline.noSetups')}</p>
      ) : (
        <ul className="entity-list">
          {setups.map((setup) => (
            <li key={setup.id} className={setup.proposed ? 'proposed' : ''}>
              {editing?.id === setup.id ? (
                <form className="stack" onSubmit={(e) => void saveEdit(e)}>
                  <SetupForm
                    draft={editing.draft}
                    threads={threads}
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
                    <strong>{setup.description}</strong>
                    <select
                      aria-label={t('outline.status')}
                      value={setup.status}
                      onChange={(e) =>
                        void run(() => api.updateSetup(slug, setup.id, { status: e.target.value as SetupStatus }))
                      }
                    >
                      {SETUP_STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {t(`setupStatus.${s}`)}
                        </option>
                      ))}
                    </select>
                    {setup.proposed && <span className="badge proposed">{t('bible.proposed')}</span>}
                  </div>
                  {setup.payoff && (
                    <p>
                      {t('outline.payoff')}: {setup.payoff}
                    </p>
                  )}
                  <p className="muted">
                    {t('outline.plantedPlan', { chapter: setup.planted_chapter ?? t('outline.flexible') })}
                    {' · '}
                    {t('outline.payoffPlan', { chapter: setup.payoff_chapter ?? t('outline.flexible') })}
                    {setup.resolved_chapter && ` · ${t('outline.resolvedIn', { number: setup.resolved_chapter })}`}
                    {threadTitle(setup.thread_id) && ` · ${threadTitle(setup.thread_id)}`}
                  </p>
                  <div className="row">
                    {setup.proposed && (
                      <button
                        className="small"
                        onClick={() => void run(() => api.updateSetup(slug, setup.id, { proposed: false }))}
                      >
                        {t('bible.confirm')}
                      </button>
                    )}
                    <button className="small secondary" onClick={() => startEdit(setup)}>
                      {t('common.edit')}
                    </button>
                    <button
                      className="small danger"
                      onClick={() => {
                        if (confirm(t('outline.confirmDelete', { name: setup.description })))
                          void run(() => api.deleteSetup(slug, setup.id))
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
        <SetupForm draft={draft} threads={threads} onChange={(patch) => setDraft({ ...draft, ...patch })} />
        <div className="row">
          <button type="submit">{t('outline.addSetup')}</button>
        </div>
      </form>
    </section>
  )
}

export default function OutlineTab({ slug }: { slug: string }) {
  const [threads, setThreads] = useState<PlotThread[]>([])
  const [setups, setSetups] = useState<Setup[]>([])
  const [error, setError] = useState<unknown>(null)

  const reload = useCallback(
    () =>
      Promise.all([api.listThreads(slug), api.listSetups(slug)])
        .then(([th, se]) => {
          setThreads(th)
          setSetups(se)
        })
        .catch(setError),
    [slug],
  )
  useEffect(() => {
    void reload()
  }, [reload])

  return (
    <>
      <ErrorMessage error={error} />
      <OutlineEditor slug={slug} onGenerated={reload} />
      <DeriveCard slug={slug} reload={reload} />
      <ThreadsCard slug={slug} threads={threads} reload={reload} />
      <SetupsCard slug={slug} setups={setups} threads={threads} reload={reload} />
    </>
  )
}
