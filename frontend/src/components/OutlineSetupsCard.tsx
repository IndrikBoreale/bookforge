import { useTranslation } from 'react-i18next'
import { outlineApi, SETUP_STATUSES, type PlotThread, type Setup, type SetupInput, type SetupStatus } from '../outlineApi'
import { useCrudList } from '../useCrudList'
import EditableList from './EditableList'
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

const setupDraft = (setup: Setup): SetupDraft => ({
  description: setup.description,
  payoff: setup.payoff,
  planted: chapterText(setup.planted_chapter),
  payoffChapter: chapterText(setup.payoff_chapter),
  threadId: setup.thread_id ? String(setup.thread_id) : '',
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
  const list = useCrudList<Setup, SetupDraft, Partial<SetupInput>>({
    create: (data) => outlineApi.createSetup(slug, data),
    update: (id, data) => outlineApi.updateSetup(slug, id, data),
    remove: (id) => outlineApi.deleteSetup(slug, id),
    emptyDraft: emptySetup,
    toDraft: setupDraft,
    toPayload: setupPayload,
    reload,
  })

  const threadTitle = (id: number | null) => threads.find((th) => th.id === id)?.title

  return (
    <section className="card">
      <h3>{t('outline.setups')}</h3>
      <p className="muted">{t('outline.setupsIntro')}</p>
      <EditableList
        items={setups}
        list={list}
        name={(setup) => setup.description}
        head={(setup) => (
          <select
            aria-label={t('outline.status')}
            value={setup.status}
            onChange={(e) => list.patch(setup, { status: e.target.value as SetupStatus })}
          >
            {SETUP_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`setupStatus.${s}`)}
              </option>
            ))}
          </select>
        )}
        body={(setup) => (
          <>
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
          </>
        )}
        form={(draft, onChange) => <SetupForm draft={draft} threads={threads} onChange={onChange} />}
        confirm={(setup) => list.patch(setup, { proposed: false })}
        empty={t('outline.noSetups')}
        addLabel={t('outline.addSetup')}
        deleteKey="outline.confirmDelete"
      />
    </section>
  )
}
