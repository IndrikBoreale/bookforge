import { useTranslation } from 'react-i18next'
import { THREAD_STATUSES, type PlotThread, type ThreadStatus } from '../outlineApi'
import EditableList from './EditableList'
import { ChapterField } from './outlineFields'
import ListSection from './OutlineListSection'
import type { ThreadDraft, useThreadList } from './outlineLists'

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

type Props = {
  /** Null while they load */
  threads: PlotThread[] | null
  list: ReturnType<typeof useThreadList>
  /** Claude is replacing the proposals: nothing typed into one meanwhile could stay. */
  locked: boolean
}

export default function ThreadsCard({ threads, list, locked }: Props) {
  const { t } = useTranslation()

  return (
    <ListSection kind="threads" items={threads} error={list.error} locked={locked}>
      <EditableList
        items={threads ?? []}
        locked={locked}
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
    </ListSection>
  )
}
