import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import {
  Activity,
  Bot,
  CircleCheck,
  ListChecks,
  MessageSquareText,
  OctagonX,
  PenLine,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import { activityApi, type ActivityEvent, type ActivityKind } from '../activityApi'
import { useCostUpdates } from '../costUpdates'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import EmptyState from './ui/EmptyState'
import Skeleton from './ui/Skeleton'
import { relative, textKey } from './activityText'
import '../styles/activity.css'

const ICONS: Record<ActivityKind, { icon: LucideIcon; tone?: 'ok' | 'warn' | 'bad' }> = {
  chapter_drafted: { icon: PenLine },
  chapter_approved: { icon: CircleCheck, tone: 'ok' },
  check_done: { icon: ListChecks },
  contradictions_found: { icon: TriangleAlert, tone: 'warn' },
  beta_report_done: { icon: MessageSquareText, tone: 'ok' },
  autopilot_finished: { icon: Bot, tone: 'ok' },
  autopilot_failed: { icon: OctagonX, tone: 'bad' },
}

function target(event: ActivityEvent): string {
  const base = `/projects/${encodeURIComponent(event.project)}`
  if (event.kind === 'beta_report_done') return `${base}/beta-readers`
  return event.chapter ? `${base}/chapters/${event.chapter}` : base
}

/** Newest events of one project (`slug`) or, without it, of all projects. */
export default function ActivityFeed({ slug }: { slug?: string }) {
  const { t, i18n } = useTranslation()
  const { data, loading, error, reload } = useApiData(
    () => (slug ? activityApi.project(slug) : activityApi.all()),
    [slug],
  )
  // The requests and jobs that may cost something are also those with an event
  useCostUpdates(reload)

  return (
    <section className="card activity-feed">
      <h2>{t('activity.heading')}</h2>
      {loading && !data && <Skeleton lines={4} />}
      <ErrorMessage error={error} />
      {data && data.length === 0 && (
        <EmptyState icon={Activity} title={t('activity.empty')} text={t('activity.emptyHint')} />
      )}
      {data && data.length > 0 && (
        <ul className="activity-list">
          {data.map((event) => {
            const { icon: Icon, tone } = ICONS[event.kind]
            return (
              <li key={`${event.project}-${event.id}`}>
                <span className={`activity-icon ${tone ?? ''}`} aria-hidden>
                  <Icon size={15} />
                </span>
                <Link to={target(event)}>
                  <span>{t(textKey(event), { chapter: event.chapter, count: Number(event.params.count ?? 0) })}</span>
                  <span className="muted">
                    {!slug && `${event.project_title} · `}
                    <time dateTime={event.created_at} title={new Date(event.created_at).toLocaleString(i18n.language)}>
                      {relative(event.created_at, i18n.language)}
                    </time>
                  </span>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
