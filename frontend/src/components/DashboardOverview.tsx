import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { BookPlus, PenLine } from 'lucide-react'
import type { Project } from '../api'
import { useBookStats } from '../useBookStats'
import BookCover from './BookCover'
import HomeTotals from './HomeTotals'
import EmptyState from './ui/EmptyState'
import Skeleton from './ui/Skeleton'
import { useErrorText } from './useErrorText'
import { useFormat } from '../useFormat'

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
  const errorText = useErrorText()
  const numbers = useBookStats(projects)
  const { stats, failed, isFailed, loading: counting, reload } = numbers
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

  return (
    <div className="stack overview">
      <header className="hero">
        <div className="hero-main">
          <BookCover project={last} />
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

      <HomeTotals projects={projects} numbers={numbers} />

      <section className="card">
        <h2>{t('projects.heading')}</h2>
        <div className="project-grid">
          {projects.map((p) => {
            const s = stats?.[p.slug]
            return (
              <Link key={p.slug} to={`/projects/${encodeURIComponent(p.slug)}`} className="project-tile">
                <BookCover project={p} />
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
        {projects.some((p) => !p.genre) && <p className="hint warn">{t('projects.legacyHint')}</p>}
      </section>
    </div>
  )
}
