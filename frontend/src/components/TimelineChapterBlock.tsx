import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PLAN_STATUSES } from '../chaptersApi'
import { timelineApi, STATE_FIELDS, type ChapterTimeline, type EntityState, type StateAsOf, type StateFields, type TimelineOverview } from '../timelineApi'
import { useAction } from '../useApi'
import { useEditForm } from '../useEditForm'
import { ask, useLoss } from '../useLoss'
import { useOpenIds } from '../useOpenForms'
import { ErrorMessage } from './ErrorMessage'
import StateCheckPanel from './StateCheckPanel'

const emptyFields = (): StateFields => ({
  location: '',
  condition: '',
  knowledge: '',
  possessions: '',
  relationships: '',
  special: '',
})

function StateForm({
  initial,
  scope,
  locked,
  onSave,
  onCancel,
}: {
  initial: StateFields
  /** Of a proposal, which new ones replace. */
  scope?: string
  /** Claude writes new proposals. */
  locked: boolean
  /** Stores the values and closes the form; rejects if that failed. */
  onSave: (fields: StateFields) => Promise<unknown>
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const { values, edit, busy, form } = useEditForm(initial, onSave, { scope, busy: locked })
  return (
    <form {...form} className="stack entity-form">
      <p className="muted small-text">{t('timeline.fieldsHint')}</p>
      {STATE_FIELDS.map((f) => (
        <label key={f}>
          {t(`timeline.field.${f}`)}
          <input value={values[f]} onChange={(e) => edit({ [f]: e.target.value })} />
        </label>
      ))}
      <div className="row">
        <button type="submit" disabled={busy}>
          {t('common.save')}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
}

type TimeDraft = { time_anchor: string; duration: string; events: string }

// Events are edited as text, one per line
const toTime = (draft: TimeDraft) => ({
  ...draft,
  events: draft.events
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean),
})

function TimeForm({
  entry,
  locked,
  onSave,
  onCancel,
}: {
  entry: ChapterTimeline['timeline']
  locked: boolean
  onSave: (time: ReturnType<typeof toTime>) => Promise<unknown>
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const initial = {
    time_anchor: entry?.time_anchor ?? '',
    duration: entry?.duration ?? '',
    events: (entry?.events ?? []).join('\n'),
  }
  const { values, edit, busy, form } = useEditForm<TimeDraft>(initial, (draft) => onSave(toTime(draft)), {
    comparable: toTime,
    busy: locked,
  })
  return (
    <form {...form} className="stack entity-form">
      <label>
        {t('timeline.anchor')}
        <input
          value={values.time_anchor}
          placeholder={t('timeline.anchorPlaceholder')}
          onChange={(e) => edit({ time_anchor: e.target.value })}
        />
      </label>
      <label>
        {t('timeline.duration')}
        <input value={values.duration} onChange={(e) => edit({ duration: e.target.value })} />
      </label>
      <label>
        {t('timeline.events')}
        <textarea rows={3} value={values.events} onChange={(e) => edit({ events: e.target.value })} />
      </label>
      <div className="row">
        <button type="submit" disabled={busy}>
          {t('common.save')}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
}

function StateLines({ state }: { state: StateFields }) {
  const { t } = useTranslation()
  return (
    <ul className="state-lines">
      {STATE_FIELDS.filter((f) => state[f]).map((f) => (
        <li key={f}>
          <span className="muted">{t(`timeline.field.${f}`)}:</span> {state[f]}
        </li>
      ))}
    </ul>
  )
}

export default function ChapterBlock({
  slug,
  chapter,
  entities,
  onChanged,
}: {
  slug: string
  chapter: ChapterTimeline
  entities: TimelineOverview['entities']
  onChanged: () => Promise<unknown>
}) {
  const { t } = useTranslation()
  const [editingTime, setEditingTime] = useState(false)
  const states = useOpenIds<number | 'new'>()
  const [newEntity, setNewEntity] = useState<number | ''>('')
  const { attempt, busy, busyKey, error } = useAction()
  const asOfAction = useAction()
  const [asOf, setAsOf] = useState<StateAsOf | null>(null)
  const loss = useLoss()
  const scope = `timeline-${chapter.number}`
  // The proposals are replaced: nothing typed into one meanwhile could stay
  const proposing = busyKey === 'propose'
  const names = new Map(entities.map((e) => [e.id, e.name]))
  const entry = chapter.timeline
  const hasProposals =
    entry?.status === 'proposed' || chapter.states.some((s) => s.status === 'proposed')
  const used = new Set(chapter.states.map((s) => s.entity_id))

  /** Stores something and loads the chapter anew; then `done` closes the form. Rejects on failure. */
  const store = (key: string, fn: () => Promise<unknown>, done?: () => void) =>
    attempt(async () => {
      await fn()
      await onChanged()
      done?.()
      if (asOf) setAsOf(await timelineApi.stateAsOf(slug, chapter.number))
    }, key)

  const run = (key: string, fn: () => Promise<unknown>) => store(key, fn).catch(() => {}) // `error` shows it

  /** Confirmed changes and the time that is being edited stay. */
  function propose() {
    if (ask(loss('replacesProposal', scope))) void run('propose', () => timelineApi.proposeTimeline(slug, chapter.number))
  }

  async function toggleAsOf() {
    if (asOf) return setAsOf(null)
    const state = await asOfAction.run(() => timelineApi.stateAsOf(slug, chapter.number))
    if (state) setAsOf(state)
  }

  return (
    <li className={hasProposals ? 'proposed' : undefined}>
      <div className="row spread">
        <h3>
          {t('chapters.label', { number: chapter.number })}
          {chapter.title && `: ${chapter.title}`}{' '}
          <span className="badge">{t(`chapterStatus.${chapter.chapter_status}`)}</span>
          {hasProposals && <span className="badge proposed">{t('common.proposed')}</span>}
        </h3>
        <div className="row">
          {!PLAN_STATUSES.includes(chapter.chapter_status) && (
            <button
              className="small secondary"
              disabled={busy}
              onClick={propose}
            >
              {proposing ? t('common.working') : t('timeline.propose')}
            </button>
          )}
          {hasProposals && (
            <button
              className="small"
              disabled={busy}
              onClick={() => void run('confirm', () => timelineApi.confirmTimeline(slug, chapter.number))}
            >
              {t('timeline.confirmAll')}
            </button>
          )}
        </div>
      </div>
      <ErrorMessage error={[error, asOfAction.error]} />

      {editingTime ? (
        <TimeForm
          entry={entry}
          locked={proposing}
          onCancel={() => setEditingTime(false)}
          onSave={(time) =>
            store('time', () => timelineApi.setTimelineEntry(slug, chapter.number, time), () => setEditingTime(false))
          }
        />
      ) : (
        <div className="stack">
          <p>
            <strong>{t('timeline.anchor')}:</strong>{' '}
            {entry?.time_anchor || <span className="muted">{t('timeline.noAnchor')}</span>}
            {entry?.duration && <span className="muted"> ({entry.duration})</span>}{' '}
            <button className="small secondary" onClick={() => setEditingTime(true)}>
              {t('common.edit')}
            </button>
          </p>
          {entry && entry.events.length > 0 && (
            <ul className="state-lines">
              {entry.events.map((ev, i) => (
                <li key={i}>{ev}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <h4>{t('timeline.changes')}</h4>
      {chapter.states.length === 0 && <p className="muted">{t('timeline.noChanges')}</p>}
      <ul className="entity-list" inert={proposing}>
        {chapter.states.map((s: EntityState) => (
          <li key={s.id} className={s.status}>
            <div className="entity-head">
              <strong>{names.get(s.entity_id) ?? s.entity_id}</strong>
              {s.status === 'proposed' && <span className="badge proposed">{t('common.proposed')}</span>}
            </div>
            {states.isOpen(s.id) ? (
              <StateForm
                initial={s}
                scope={s.status === 'proposed' ? scope : undefined}
                locked={proposing}
                onCancel={() => states.close(s.id)}
                onSave={(fields) =>
                  store(
                    'state',
                    () => timelineApi.updateState(slug, s.id, { ...fields, status: 'confirmed' }),
                    () => states.close(s.id),
                  )
                }
              />
            ) : (
              <>
                <StateLines state={s} />
                <div className="row">
                  {s.status === 'proposed' && (
                    <button
                      className="small"
                      onClick={() => void run('state', () => timelineApi.updateState(slug, s.id, { status: 'confirmed' }))}
                    >
                      {t('common.confirm')}
                    </button>
                  )}
                  <button className="small secondary" onClick={() => states.open(s.id)}>
                    {t('common.edit')}
                  </button>
                  <button
                    className="small danger"
                    onClick={() => void run('state', () => timelineApi.deleteState(slug, s.id))}
                  >
                    {t('common.delete')}
                  </button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>

      {states.isOpen('new') && newEntity !== '' ? (
        <StateForm
          initial={emptyFields()}
          locked={proposing}
          onCancel={() => states.close('new')}
          onSave={(fields) =>
            store(
              'state',
              () => timelineApi.createState(slug, chapter.number, { ...fields, entity_id: Number(newEntity) }),
              () => {
                states.close('new')
                setNewEntity('')
              },
            )
          }
        />
      ) : (
        <div className="row">
          <select
            aria-label={t('timeline.entity')}
            value={newEntity}
            onChange={(e) => setNewEntity(e.target.value ? Number(e.target.value) : '')}
          >
            <option value="">{t('timeline.chooseEntity')}</option>
            {entities
              .filter((e) => !used.has(e.id))
              .map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
          </select>
          <button className="small secondary" disabled={newEntity === ''} onClick={() => states.open('new')}>
            {t('timeline.addChange')}
          </button>
          <button className="small secondary" onClick={() => void toggleAsOf()}>
            {asOf ? t('timeline.hideState') : t('timeline.showState')}
          </button>
        </div>
      )}

      {asOf && (
        <div className="library-detail stack">
          <strong>{t('timeline.stateAtEnd', { number: chapter.number })}</strong>
          {asOf.time_anchor && <span className="muted">{asOf.time_anchor}</span>}
          {asOf.states.length === 0 ? (
            <p className="muted">{t('timeline.noState')}</p>
          ) : (
            asOf.states.map((m) => (
              <div key={m.entity_id}>
                <strong>{m.name}</strong>
                <ul className="state-lines">
                  {STATE_FIELDS.filter((f) => m[f]).map((f) => (
                    <li key={f}>
                      <span className="muted">{t(`timeline.field.${f}`)}:</span> {m[f]}{' '}
                      <span className="muted small-text">
                        ({t('timeline.since', { number: m.since[f] })})
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      )}

      {!PLAN_STATUSES.includes(chapter.chapter_status) && chapter.number > 1 && (
        <StateCheckPanel slug={slug} number={chapter.number} />
      )}
    </li>
  )
}
