import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { useLiveCosts } from '../costUpdates'
import { costsApi } from '../costsApi'
import type { useBookStats } from '../useBookStats'
import { useFormat } from '../useFormat'
import ActivityFeed from './ActivityFeed'
import Collapsible from './ui/Collapsible'
import KpiCard from './ui/KpiCard'
import { useMoney } from './useCosts'

/** Running total of `value` over items sorted by `at`, for a sparkline. */
function cumulative<T>(items: T[], at: (item: T) => string, value: (item: T) => number) {
  let sum = 0
  return [...items].sort((a, b) => at(a).localeCompare(at(b))).map((item) => (sum += value(item)))
}

/** The end of the home page: key figures over all books and what happened lately, closed at first. */
export default function HomeTotals({ projects, numbers }: { projects: Project[]; numbers: ReturnType<typeof useBookStats> }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = useMoney()
  const { stats, failed } = numbers
  // Errors are ignored: the KPI then stays at its placeholder.
  const costs = useLiveCosts(() => {
    const now = new Date()
    return costsApi.overallCosts(new Date(now.getFullYear(), now.getMonth(), 1))
  }, []).data

  const all = projects.flatMap((p) => stats?.[p.slug] ?? [])
  const chapters = all.flatMap((s) => s.chapters)
  const sum = (key: 'words' | 'approved' | 'issues') => all.reduce((n, s) => n + s[key], 0)
  const approvedDates = chapters.filter((c) => c.approved_at)
  const dash = stats ? null : '–'
  const covered = failed.length
    ? t('ui.inProjectsOf', { loaded: projects.length - failed.length, total: projects.length })
    : t('ui.inProjects', { count: projects.length })
  const noIssues = failed.length ? covered : t('ui.issuesNone')

  return (
    <Collapsible id="home-totals" title={t('home.totals')}>
      <div className="kpi-row">
        <KpiCard
          label={t('ui.kpiWords')}
          value={dash ?? fmt.number(sum('words'))}
          trend={covered}
          spark={cumulative(chapters, (c) => c.updated_at, (c) => c.word_count)}
        />
        <KpiCard
          label={t('ui.kpiApproved')}
          value={dash ?? `${sum('approved')} / ${chapters.length}`}
          trend={stats && chapters.length ? t('ui.share', { pct: Math.round((sum('approved') / chapters.length) * 100) }) : undefined}
          tone={sum('approved') ? 'ok' : undefined}
          spark={cumulative(approvedDates, (c) => c.approved_at ?? '', () => 1)}
        />
        <KpiCard
          label={t('ui.kpiIssues')}
          value={dash ?? fmt.number(sum('issues'))}
          trend={stats ? (sum('issues') ? t('ui.issuesOpen') : noIssues) : undefined}
          tone={sum('issues') ? 'bad' : failed.length ? undefined : 'ok'}
        />
        <KpiCard
          label={t('ui.kpiCosts')}
          value={costs ? money(costs.total.cost_usd) : '–'}
          trend={costs ? t('ui.calls', { count: costs.total.calls }) : undefined}
        />
      </div>
      <ActivityFeed />
    </Collapsible>
  )
}
