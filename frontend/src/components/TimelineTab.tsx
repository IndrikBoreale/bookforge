import { Clock } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { timelineApi, STATE_FIELDS, type TimelineOverview } from '../timelineApi'
import { relationsApi } from '../relationsApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import PlacesCard from './PlacesCard'
import RelationsCard from './RelationsCard'
import ScriptTimelinePanel from './ScriptTimelinePanel'
import type { ProjectTab } from '../projectTab'
import ChapterBlock from './TimelineChapterBlock'
import '../styles/timeline.css'
import Intro from './ui/Intro'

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

/** Feature 5: how the characters stand to each other per chapter, and the places. */
function RelationsAndPlaces({ slug }: { slug: string }) {
  const { data, setData, error, reload } = useApiData(() => relationsApi.overview(slug), [slug])
  return (
    <>
      <ErrorMessage error={error} />
      {data && (
        <>
          <RelationsCard slug={slug} data={data} setData={setData} reload={reload} />
          <PlacesCard slug={slug} places={data.places} />
        </>
      )}
    </>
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
      <Intro textKey="timeline.intro" />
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
        ) : (
          <>
            {/* Stays mounted in the other view: a form may be open in it */}
            <ul className="entity-list timeline-list" hidden={view !== 'chapters'}>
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
            {view === 'entity' && <EntityView overview={overview} />}
          </>
        ))}
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'timeline',
  labelKey: 'tabs.timeline',
  descKey: 'tabDesc.timeline',
  order: 40,
  area: 'plan',
  icon: Clock,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => (
    <>
      <RelationsAndPlaces slug={slug} />
      <TimelineTab slug={slug} />
    </>
  ),
}
