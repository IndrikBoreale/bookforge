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
import { useErrorText } from './useErrorText'
import { useFormat } from '../useFormat'

interface Stats {
  chapters: Chapter[]
  words: number
  approved: number
  issues: number
}

interface Loaded {
  stats: Record<string, Stats>
  /** Projects whose numbers could not be loaded; the others are shown all the same. */
  failed: { project: Project; error: unknown }[]
}

/** Chapters and open issues of every project. */
async function loadStats(projects: Project[]): Promise<Loaded> {
  const loaded: Loaded = { stats: {}, failed: [] }
  await Promise.all(
    projects.map(async (project) => {
      try {
        const [chapters, issues] = await Promise.all([
          chaptersApi.listChapters(project.slug),
          chaptersApi.listIssues(project.slug, 'open'),
        ])
        const words = chapters.reduce((sum, c) => sum + c.word_count, 0)
        const approved = chapters.filter((c) => c.status === 'approved').length
        loaded.stats[project.slug] = { chapters, words, approved, issues: issues.length }
      } catch (error) {
        loaded.failed.push({ project, error })
      }
    }),
  )
  return loaded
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
  const errorText = useErrorText()
  const { data: loaded, loading: counting, reload } = useApiData(() => loadStats(projects ?? []), [projects])
  // Errors are ignored: the KPI then stays at its placeholder.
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
  const failed = (loaded?.failed ?? []).filter((f) => projects.some((p) => p.slug === f.project.slug))
  const isFailed = (p: Project) => failed.some((f) => f.project.slug === p.slug)
  // Totals only once every project has answered and at least one has numbers: until then no zeros
  const answered = projects.every((p) => loaded?.stats[p.slug] || isFailed(p))
  const stats = loaded && answered && failed.length < projects.length ? loaded.stats : null
  const lastStats = stats?.[last.slug]
  const next = lastStats?.chapters.find((c) => c.status !== 'approved')
  const base = `/projects/${encodeURIComponent(last.slug)}`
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
            {isFailed(last) && (
              <div className="hero-stats">
                <span className="warning-text">{t('ui.statsFailed')}</span>
              </div>
            )}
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

      {failed.length > 0 && (
        <p className="error" role="alert">
          {t('ui.statsPartial', { titles: failed.map((f) => f.project.title).join(', ') })} {errorText(failed[0].error)}{' '}
          <button type="button" className="small secondary" disabled={counting} onClick={() => void reload()}>
            {t('ui.statsRetry')}
          </button>
        </p>
      )}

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
                  {isFailed(p) && <span className="warning-text">{t('ui.statsFailed')}</span>}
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
