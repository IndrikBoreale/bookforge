import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { BookPlus, PenLine } from 'lucide-react'
import type { Project } from '../api'
import { chaptersApi, type Chapter } from '../chaptersApi'
import { costsApi } from '../costsApi'
import { coverColor, initials } from '../cover'
import { useApiData } from '../useApi'
import EmptyState from './ui/EmptyState'
import KpiCard from './ui/KpiCard'
import Skeleton from './ui/Skeleton'
import { useMoney } from './useCosts'
import { useFormat } from '../useFormat'

interface Stats {
  chapters: Chapter[]
  words: number
  approved: number
  issues: number
}

/** Chapters and open issues of every project; a project that fails to load counts as empty. */
async function loadStats(projects: Project[]): Promise<Record<string, Stats>> {
  const entries = await Promise.all(
    projects.map(async (p) => {
      const [chapters, issues] = await Promise.all([
        chaptersApi.listChapters(p.slug).catch(() => [] as Chapter[]),
        chaptersApi.listIssues(p.slug, 'open').catch(() => []),
      ])
      const words = chapters.reduce((sum, c) => sum + c.word_count, 0)
      const approved = chapters.filter((c) => c.status === 'approved').length
      return [p.slug, { chapters, words, approved, issues: issues.length }] as const
    }),
  )
  return Object.fromEntries(entries)
}

/** Running total of `value` over items sorted by `at`, for a sparkline. */
function cumulative<T>(items: T[], at: (item: T) => string, value: (item: T) => number) {
  let sum = 0
  return [...items].sort((a, b) => at(a).localeCompare(at(b))).map((item) => (sum += value(item)))
}

function Progress({ done, total }: { done: number; total: number }) {
  return (
    <span className="meter" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
      <span style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
    </span>
  )
}

/** Dashboard top: hero of the last edited project, KPI row and the project grid. */
export default function DashboardOverview({ projects, loading }: { projects: Project[] | null; loading: boolean }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = useMoney()
  // Errors are ignored: the KPIs then stay at their placeholders.
  const stats = useApiData(() => loadStats(projects ?? []), [projects]).data
  const costs = useApiData(() => {
    const now = new Date()
    return costsApi.overallCosts(new Date(now.getFullYear(), now.getMonth(), 1))
  }, []).data

  if (!projects) return loading ? <Skeleton height={180} /> : null
  if (projects.length === 0)
    return (
      <section className="card">
        <EmptyState icon={BookPlus} title={t('ui.noProjects')} text={t('ui.noProjectsHint')} />
      </section>
    )

  const last = projects.reduce((a, b) => (b.updated_at > a.updated_at ? b : a))
  const lastStats = stats?.[last.slug]
  const next = lastStats?.chapters.find((c) => c.status !== 'approved')
  const base = `/projects/${encodeURIComponent(last.slug)}`
  const all = stats ? Object.values(stats) : []
  const chapters = all.flatMap((s) => s.chapters)
  const sum = (key: 'words' | 'approved' | 'issues') => all.reduce((n, s) => n + s[key], 0)
  const approvedDates = chapters.filter((c) => c.approved_at)
  const dash = stats ? null : '–'

  return (
    <div className="stack overview">
      <header className="hero">
        <div className="hero-main">
          <div className="cover" style={{ background: coverColor(last) }} aria-hidden>
            {initials(last.title)}
          </div>
          <div className="hero-text">
            <span className="kpi-label">{t('ui.lastProject')}</span>
            <h1>
              <Link to={base}>{last.title}</Link>
            </h1>
            <div className="labels">
              {last.genre && <span className="badge">{t(`genre.${last.genre}`)}</span>}
              <span className="badge">{t(`bookLanguage.${last.language}`)}</span>
            </div>
            {lastStats && (
              <div className="hero-stats">
                <span>{t('ui.chaptersApproved', { done: lastStats.approved, total: lastStats.chapters.length })}</span>
                <span>{t('ui.words', { n: fmt.number(lastStats.words) })}</span>
                <Progress done={lastStats.approved} total={lastStats.chapters.length} />
              </div>
            )}
          </div>
          <div className="hero-actions">
            <Link to={next ? `${base}/chapters/${next.number}` : `${base}/chapters`} className="button">
              <PenLine size={16} />
              {t('shell.continue')}
            </Link>
          </div>
        </div>
      </header>

      <div className="kpi-row">
        <KpiCard
          label={t('ui.kpiWords')}
          value={dash ?? fmt.number(sum('words'))}
          trend={t('ui.inProjects', { count: projects.length })}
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
          trend={stats ? t(sum('issues') ? 'ui.issuesOpen' : 'ui.issuesNone') : undefined}
          tone={sum('issues') ? 'bad' : 'ok'}
        />
        <KpiCard
          label={t('ui.kpiCosts')}
          value={costs ? money(costs.total.cost_usd) : '–'}
          trend={costs ? t('ui.calls', { count: costs.total.calls }) : undefined}
        />
      </div>

      <section className="card">
        <h2>{t('projects.heading')}</h2>
        <div className="project-grid">
          {projects.map((p) => {
            const s = stats?.[p.slug]
            return (
              <Link key={p.slug} to={`/projects/${encodeURIComponent(p.slug)}`} className="project-tile">
                <div className="cover" style={{ background: coverColor(p) }} aria-hidden>
                  {initials(p.title)}
                </div>
                <span>
                  <strong>{p.title}</strong>
                  {p.genre ? t(`genre.${p.genre}`) : t('genre.none')} · {t(`bookLanguage.${p.language}`)}
                  {s && <span>{t('ui.words', { n: fmt.number(s.words) })}</span>}
                  {s && <Progress done={s.approved} total={s.chapters.length} />}
                </span>
              </Link>
            )
          })}
        </div>
        {projects.some((p) => !p.genre) && <p className="hint">{t('projects.legacyHint')}</p>}
      </section>
    </div>
  )
}
