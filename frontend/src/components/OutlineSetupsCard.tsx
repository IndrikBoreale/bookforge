import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, SETUP_STATUSES, type PlotThread, type Setup, type SetupStatus } from '../outlineApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { chapterText, chapterValue } from './outlineChapters'
import { ChapterField } from './outlineFields'

type SetupDraft = { description: string; payoff: string; planted: string; payoffChapter: string; threadId: string }

const emptySetup = (): SetupDraft => ({ description: '', payoff: '', planted: '', payoffChapter: '', threadId: '' })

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

export default function SetupsCard({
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
    await run(() => outlineApi.createSetup(slug, setupPayload(draft)), () => setDraft(emptySetup()))
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    await run(() => outlineApi.updateSetup(slug, editing.id, setupPayload(editing.draft)), () => setEditing(null))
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
                        void run(() => outlineApi.updateSetup(slug, setup.id, { status: e.target.value as SetupStatus }))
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
                        onClick={() => void run(() => outlineApi.updateSetup(slug, setup.id, { proposed: false }))}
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
                          void run(() => outlineApi.deleteSetup(slug, setup.id))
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
