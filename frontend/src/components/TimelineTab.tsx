import { Clock } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { PLAN_STATUSES } from '../chaptersApi'
import { timelineApi, STATE_FIELDS, type ChapterTimeline, type EntityState, type StateAsOf, type StateFields, type TimelineOverview } from '../timelineApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import StateCheckPanel from './StateCheckPanel'
import ScriptTimelinePanel from './ScriptTimelinePanel'
import type { ProjectTab } from '../projectTab'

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
  onSave,
  onCancel,
}: {
  initial: StateFields
  onSave: (fields: StateFields) => Promise<void>
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const [fields, setFields] = useState<StateFields>(initial)
  async function submit(e: FormEvent) {
    e.preventDefault()
    await onSave(fields)
  }
  return (
    <form className="stack entity-form" onSubmit={(e) => void submit(e)}>
      <p className="muted small-text">{t('timeline.fieldsHint')}</p>
      {STATE_FIELDS.map((f) => (
        <label key={f}>
          {t(`timeline.field.${f}`)}
          <input value={fields[f]} onChange={(e) => setFields({ ...fields, [f]: e.target.value })} />
        </label>
      ))}
      <div className="row">
        <button type="submit">{t('common.save')}</button>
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

function ChapterBlock({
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
  const [anchor, setAnchor] = useState('')
  const [duration, setDuration] = useState('')
  const [events, setEvents] = useState('')
  const [editingState, setEditingState] = useState<number | 'new' | null>(null)
  const [newEntity, setNewEntity] = useState<number | ''>('')
  const { run: act, busy, busyKey, error } = useAction()
  const asOfAction = useAction()
  const [asOf, setAsOf] = useState<StateAsOf | null>(null)
  const names = new Map(entities.map((e) => [e.id, e.name]))
  const entry = chapter.timeline
  const hasProposals =
    entry?.status === 'proposed' || chapter.states.some((s) => s.status === 'proposed')
  const used = new Set(chapter.states.map((s) => s.entity_id))

  async function run(key: string, fn: () => Promise<unknown>) {
    await act(async () => {
      await fn()
      await onChanged()
      if (asOf) setAsOf(await timelineApi.stateAsOf(slug, chapter.number))
    }, key)
  }

  function startTime() {
    setAnchor(entry?.time_anchor ?? '')
    setDuration(entry?.duration ?? '')
    setEvents((entry?.events ?? []).join('\n'))
    setEditingTime(true)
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
          {hasProposals && <span className="badge proposed">{t('bible.proposed')}</span>}
        </h3>
        <div className="row">
          {!PLAN_STATUSES.includes(chapter.chapter_status) && (
            <button
              className="small secondary"
              disabled={busy}
              onClick={() => void run('propose', () => timelineApi.proposeTimeline(slug, chapter.number))}
            >
              {busyKey === 'propose' ? t('chapter.working') : t('timeline.propose')}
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
      <ErrorMessage error={error ?? asOfAction.error} />

      {editingTime ? (
        <form
          className="stack entity-form"
          onSubmit={(e) => {
            e.preventDefault()
            void run('time', async () => {
              await timelineApi.setTimelineEntry(slug, chapter.number, {
                time_anchor: anchor,
                duration,
                events: events.split('\n'),
              })
              setEditingTime(false)
            })
          }}
        >
          <label>
            {t('timeline.anchor')}
            <input
              value={anchor}
              placeholder={t('timeline.anchorPlaceholder')}
              onChange={(e) => setAnchor(e.target.value)}
            />
          </label>
          <label>
            {t('timeline.duration')}
            <input value={duration} onChange={(e) => setDuration(e.target.value)} />
          </label>
          <label>
            {t('timeline.events')}
            <textarea rows={3} value={events} onChange={(e) => setEvents(e.target.value)} />
          </label>
          <div className="row">
            <button type="submit">{t('common.save')}</button>
            <button type="button" className="secondary" onClick={() => setEditingTime(false)}>
              {t('common.cancel')}
            </button>
          </div>
        </form>
      ) : (
        <div className="stack">
          <p>
            <strong>{t('timeline.anchor')}:</strong>{' '}
            {entry?.time_anchor || <span className="muted">{t('timeline.noAnchor')}</span>}
            {entry?.duration && <span className="muted"> ({entry.duration})</span>}{' '}
            <button className="small secondary" onClick={startTime}>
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
      <ul className="entity-list">
        {chapter.states.map((s: EntityState) => (
          <li key={s.id} className={s.status}>
            <div className="entity-head">
              <strong>{names.get(s.entity_id) ?? s.entity_id}</strong>
              {s.status === 'proposed' && <span className="badge proposed">{t('bible.proposed')}</span>}
            </div>
            {editingState === s.id ? (
              <StateForm
                initial={s}
                onCancel={() => setEditingState(null)}
                onSave={(fields) =>
                  run('state', async () => {
                    await timelineApi.updateState(slug, s.id, { ...fields, status: 'confirmed' })
                    setEditingState(null)
                  })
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
                      {t('bible.confirm')}
                    </button>
                  )}
                  <button className="small secondary" onClick={() => setEditingState(s.id)}>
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

      {editingState === 'new' && newEntity !== '' ? (
        <StateForm
          initial={emptyFields()}
          onCancel={() => setEditingState(null)}
          onSave={(fields) =>
            run('state', async () => {
              await timelineApi.createState(slug, chapter.number, { ...fields, entity_id: Number(newEntity) })
              setEditingState(null)
              setNewEntity('')
            })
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
          <button className="small secondary" disabled={newEntity === ''} onClick={() => setEditingState('new')}>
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

function EntityView({ overview }: { overview: TimelineOverview }) {
  const { t } = useTranslation()
  const [entityId, setEntityId] = useState<number | ''>('')
  const rows = overview.chapters.flatMap((c) =>
    c.states.filter((s) => s.entity_id === entityId).map((s) => ({ chapter: c, state: s })),
  )
  return (
    <div className="stack">
      <select
        aria-label={t('timeline.entity')}
        value={entityId}
        onChange={(e) => setEntityId(e.target.value ? Number(e.target.value) : '')}
      >
        <option value="">{t('timeline.chooseEntity')}</option>
        {overview.entities.map((e) => (
          <option key={e.id} value={e.id}>
            {e.name}
          </option>
        ))}
      </select>
      {entityId !== '' &&
        (rows.length === 0 ? (
          <p className="muted">{t('timeline.noChanges')}</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>{t('book.chapter')}</th>
                {STATE_FIELDS.map((f) => (
                  <th key={f}>{t(`timeline.field.${f}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ chapter, state }) => (
                <tr key={state.id} className={state.status}>
                  <td>
                    {chapter.number}
                    {chapter.timeline?.time_anchor && (
                      <div className="muted small-text">{chapter.timeline.time_anchor}</div>
                    )}
                  </td>
                  {STATE_FIELDS.map((f) => (
                    <td key={f}>{state[f]}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        ))}
    </div>
  )
}

export default function TimelineTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const { data: overview, error, reload } = useApiData(() => timelineApi.getTimeline(slug), [slug])
  const [view, setView] = useState<'chapters' | 'entity'>('chapters')

  return (
    <section className="card stack">
      <ScriptTimelinePanel slug={slug} onChaptersChanged={reload} />
      <h3>{t('timeline.chapterTitle')}</h3>
      <p className="muted">{t('timeline.intro')}</p>
      <div className="row">
        <select
          aria-label={t('timeline.view')}
          value={view}
          onChange={(e) => setView(e.target.value as 'chapters' | 'entity')}
        >
          <option value="chapters">{t('timeline.byChapter')}</option>
          <option value="entity">{t('timeline.byEntity')}</option>
        </select>
      </div>
      <ErrorMessage error={error} />
      {overview &&
        (overview.chapters.length === 0 ? (
          <EmptyState icon={Clock} title={t('timeline.empty')} />
        ) : view === 'chapters' ? (
          <ul className="entity-list timeline-list">
            {overview.chapters.map((c) => (
              <ChapterBlock
                key={c.number}
                slug={slug}
                chapter={c}
                entities={overview.entities}
                onChanged={reload}
              />
            ))}
          </ul>
        ) : (
          <EntityView overview={overview} />
        ))}
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'timeline',
  labelKey: 'tabs.timeline',
  order: 50,
  group: 'write',
  icon: Clock,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <TimelineTab slug={slug} />,
}
