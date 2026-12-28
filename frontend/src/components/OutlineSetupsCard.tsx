import { useTranslation } from 'react-i18next'
import { SETUP_STATUSES, type PlotThread, type Setup, type SetupStatus } from '../outlineApi'
import EditableList from './EditableList'
import { ChapterField } from './outlineFields'
import ListSection from './OutlineListSection'
import type { SetupDraft, useSetupList } from './outlineLists'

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

type Props = {
  /** Null while they load */
  setups: Setup[] | null
  threads: PlotThread[]
  list: ReturnType<typeof useSetupList>
  /** Claude is replacing the proposals: nothing typed into one meanwhile could stay. */
  locked: boolean
}

export default function SetupsCard({ setups, threads, list, locked }: Props) {
  const { t } = useTranslation()
  const threadTitle = (id: number | null) => threads.find((th) => th.id === id)?.title

  return (
    <ListSection kind="setups" items={setups} error={list.error} locked={locked}>
      <EditableList
        items={setups ?? []}
        locked={locked}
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
    </ListSection>
  )
}
