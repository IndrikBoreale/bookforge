import { BookOpenText, CalendarClock, History, Users, Waypoints } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { chaptersApi } from '../chaptersApi'
import { useApiData } from '../useApi'
import { relative, textKey } from './activityText'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import Skeleton from './ui/Skeleton'
import '../styles/storyOverview.css'

type Props = {
  slug: string
  number: number
  /** Open by default until the chapter has text */
  hasDraft: boolean
  /** Changes when the plan is saved, so the named characters follow it */
  planKey: string
}

function Block({ icon: Icon, title, children }: { icon: typeof Users; title: string; children: ReactNode }) {
  return (
    <div className="briefing-block stack">
      <h4>
        <Icon size={15} aria-hidden /> {title}
      </h4>
      {children}
    </div>
  )
}

/** M29: before writing, one card with the previous chapter's end, what is due, where the characters stand. */
export default function ChapterBriefing({ slug, number, hasDraft, planKey }: Props) {
  const { t, i18n } = useTranslation()
  const { data, loading, error } = useApiData(() => chaptersApi.briefing(slug, number), [slug, number, planKey])
  const due = (data?.threads.length ?? 0) + (data?.setups.length ?? 0)

  return (
    <Collapsible
      // Folded or open is remembered separately before and after the first draft
      id={`chapter-briefing-${hasDraft ? 'written' : 'new'}`}
      title={t('storyOverview.briefing.title')}
      defaultOpen={!hasDraft}
      actions={due > 0 && <span className="badge briefing-due">{t('storyOverview.briefing.dueCount', { count: due })}</span>}
    >
      {loading && !data && <Skeleton lines={4} />}
      <ErrorMessage error={error} />
      {data && (
        <div className="briefing-grid">
          <Block icon={BookOpenText} title={data.previous ? t('storyOverview.briefing.previous', { n: data.previous.number }) : t('storyOverview.briefing.start')}>
            {data.previous ? (
              <>
                {data.previous.title && <strong>{data.previous.title}</strong>}
                {data.previous.summary && <p className="muted">{data.previous.summary}</p>}
                {data.previous.ending && <blockquote className="briefing-ending">{data.previous.ending}</blockquote>}
              </>
            ) : (
              <p className="muted">{t('storyOverview.briefing.firstChapter')}</p>
            )}
          </Block>

          <Block icon={Waypoints} title={t('storyOverview.briefing.due')}>
            {due === 0 ? (
              <p className="muted">{t('storyOverview.briefing.nothingDue')}</p>
            ) : (
              <ul className="briefing-list">
                {data.threads.map((thread) => (
                  <li key={`t${thread.id}`}>
                    <span className={`badge due-${thread.due}`}>{t(`storyOverview.briefing.badge.${thread.due}`)}</span>
                    {t('storyOverview.briefing.thread', { title: thread.title })}
                  </li>
                ))}
                {data.setups.map((setup) => (
                  <li key={`s${setup.id}`}>
                    <span className={`badge due-${setup.due}`}>{t(`storyOverview.briefing.badge.${setup.due}`)}</span>
                    {t('storyOverview.briefing.setup', { description: setup.description })}
                    {setup.payoff && <span className="muted"> → {setup.payoff}</span>}
                  </li>
                ))}
              </ul>
            )}
            <Link className="small-link" to={`/projects/${encodeURIComponent(slug)}/outline`}>
              {t('storyOverview.briefing.toOutline')}
            </Link>
          </Block>

          <Block icon={Users} title={t('storyOverview.briefing.characters')}>
            {data.time_anchor && (
              <span className="muted">
                <CalendarClock size={13} aria-hidden /> {data.time_anchor}
              </span>
            )}
            {data.characters.length === 0 ? (
              <p className="muted">{t('storyOverview.briefing.noStates')}</p>
            ) : (
              <ul className="briefing-list">
                {data.characters.map((c) => (
                  <li key={c.entity_id}>
                    <strong>{c.name}</strong>
                    {[c.location, c.condition].filter(Boolean).length > 0 && (
                      <span className="muted"> · {[c.location, c.condition].filter(Boolean).join(' · ')}</span>
                    )}
                    {c.knowledge && <div className="muted briefing-knows">{t('storyOverview.briefing.knows', { what: c.knowledge })}</div>}
                  </li>
                ))}
              </ul>
            )}
          </Block>

          {data.activity.length > 0 && (
            <Block icon={History} title={t('storyOverview.briefing.activity')}>
              <ul className="briefing-list">
                {data.activity.map((event) => (
                  <li key={event.id}>
                    {t(textKey(event), { chapter: event.chapter, count: Number(event.params.count ?? 0) })}{' '}
                    <time className="muted" dateTime={event.created_at}>
                      {relative(event.created_at, i18n.language)}
                    </time>
                  </li>
                ))}
              </ul>
            </Block>
          )}
        </div>
      )}
    </Collapsible>
  )
}
