import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  SETUP_STATUSES,
  THREAD_STATUSES,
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

function ThreadsCard({ slug, threads, reload }: { slug: string; threads: PlotThread[]; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState<unknown>(null)

  async function run(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await reload()
    } catch (err) {
      setError(err)
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    await run(() => api.createThread(slug, { title: title.trim(), description }))
    setTitle('')
    setDescription('')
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
                  <button className="small" onClick={() => void run(() => api.updateThread(slug, thread.id, { proposed: false }))}>
                    {t('bible.confirm')}
                  </button>
                )}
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
            </li>
          ))}
        </ul>
      )}
      <form className="row" onSubmit={(e) => void add(e)}>
        <label>
          {t('outline.title')}
          <input value={title} onChange={(e) => setTitle(e.target.value)} required />
        </label>
        <label className="grow">
          {t('outline.description')}
          <input value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <button type="submit">{t('outline.addThread')}</button>
      </form>
    </section>
  )
}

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
  const [description, setDescription] = useState('')
  const [payoff, setPayoff] = useState('')
  const [planted, setPlanted] = useState('')
  const [payoffChapter, setPayoffChapter] = useState('')
  const [error, setError] = useState<unknown>(null)

  async function run(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      await reload()
    } catch (err) {
      setError(err)
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    await run(() =>
      api.createSetup(slug, {
        description: description.trim(),
        payoff,
        planted_chapter: chapterValue(planted),
        payoff_chapter: chapterValue(payoffChapter),
      }),
    )
    setDescription('')
    setPayoff('')
    setPlanted('')
    setPayoffChapter('')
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
                {setup.planted_chapter && t('outline.plantedIn', { number: setup.planted_chapter })}
                {setup.payoff_chapter && ` · ${t('outline.payoffIn', { number: setup.payoff_chapter })}`}
                {setup.resolved_chapter && ` · ${t('outline.resolvedIn', { number: setup.resolved_chapter })}`}
                {threadTitle(setup.thread_id) && ` · ${threadTitle(setup.thread_id)}`}
              </p>
              <div className="row">
                {setup.proposed && (
                  <button className="small" onClick={() => void run(() => api.updateSetup(slug, setup.id, { proposed: false }))}>
                    {t('bible.confirm')}
                  </button>
                )}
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
            </li>
          ))}
        </ul>
      )}
      <form className="stack" onSubmit={(e) => void add(e)}>
        <div className="row">
          <label className="grow">
            {t('outline.setupDescription')}
            <input value={description} onChange={(e) => setDescription(e.target.value)} required />
          </label>
          <label className="grow">
            {t('outline.payoff')}
            <input value={payoff} onChange={(e) => setPayoff(e.target.value)} />
          </label>
        </div>
        <div className="row">
          <label>
            {t('outline.plantedChapter')}
            <input type="number" min={1} value={planted} onChange={(e) => setPlanted(e.target.value)} />
          </label>
          <label>
            {t('outline.payoffChapter')}
            <input type="number" min={1} value={payoffChapter} onChange={(e) => setPayoffChapter(e.target.value)} />
          </label>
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
      <ThreadsCard slug={slug} threads={threads} reload={reload} />
      <SetupsCard slug={slug} setups={setups} threads={threads} reload={reload} />
    </>
  )
}
