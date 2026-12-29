import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, storedError } from '../api'
import { bookApi } from '../bookApi'
import { useApiData } from '../useApi'
import { useKeptAction } from '../useKeptAction'
import { useJob } from '../useJob'
import { isServerJobRunning } from '../jobsApi'
import JobProgress from './ui/JobProgress'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { useFormat } from '../useFormat'
import InfoTip from './ui/InfoTip'

const POLL_MS = 2000
// The author's choice for the logic review, kept in this browser; a batch unless switched off
const BATCH_KEY = 'bookforge.reviewBatch'

function savedBatch(): boolean {
  try {
    return localStorage.getItem(BATCH_KEY) !== '0'
  } catch {
    return true // localStorage not available
  }
}

type Props = {
  slug: string
  onReviewed: () => void
}

export default function BookReviewSection({ slug, onReviewed }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const navigate = useNavigate()
  const base = `/projects/${encodeURIComponent(slug)}`
  const reviewData = useApiData(() => bookApi.getBookReview(slug), [slug])
  const report = reviewData.data
  // Also for a start that an earlier view of this page sent: this one learns of the job from here,
  // which may even be done already
  const showJob = async () => {
    const started = await bookApi.reviewJob(slug)
    reviewJob.setJob(started)
    if (!started || isServerJobRunning(started)) return
    await reviewData.reload()
    onReviewed()
  }
  const reviewAction = useKeptAction(`review/${slug}`, { reload: () => showJob().catch(() => undefined) })
  const [withClaude, setWithClaude] = useState(true)
  // Batch API: half the price for the logic review, the answer can take up to a day
  const [batch, setBatch] = useState(savedBatch)
  function chooseBatch(on: boolean) {
    setBatch(on)
    try {
      localStorage.setItem(BATCH_KEY, on ? '1' : '0')
    } catch {
      // localStorage not available
    }
  }
  // M27: the review runs as a background job with a step per chapter; poll it while it runs
  const reviewJob = useJob({
    load: () => bookApi.reviewJob(slug),
    deps: [slug],
    isRunning: isServerJobRunning,
    ms: POLL_MS,
    onFinished: () => {
      void reviewData.reload()
      onReviewed()
    },
    cost: { slug, action: batch ? 'review_batch' : 'review', enabled: withClaude },
    action: reviewAction,
  })
  const { job, running } = reviewJob
  const busy = reviewAction.busy || running
  const jobError = job?.error ? storedError(job.error) : null
  const reviewError = [reviewAction.error, reviewData.error, reviewJob.pollError, jobError]

  async function review() {
    await reviewJob.start(() => bookApi.startReviewJob(slug, withClaude, withClaude && batch), reviewJob.setJob)
  }

  async function stop() {
    const stopped = await reviewAction.run(() => bookApi.cancelReviewJob(slug))
    if (stopped) reviewJob.setJob(stopped)
  }

  const phase = job?.phase === 'repeat' ? 'continuity' : job?.phase
  const steps = (['continuity', 'checks', 'summary'] as const)
    .filter((key) => key !== 'continuity' || phase === 'continuity' || withClaude)
    .map((key) => ({ key, label: t(`book.reviewSteps.${key}`) }))

  const chapterLink = (n: number, quote?: string) =>
    `${base}/chapters/${n}${quote ? `?q=${encodeURIComponent(quote)}` : ''}`

  return (
    <section className="card stack">
      <div className="row spread">
        <h3>
          {t('book.review')} <InfoTip text={t('book.reviewTip')} />
        </h3>
        <div className="row">
          <label className="check inline">
            <input type="checkbox" checked={withClaude} onChange={(e) => setWithClaude(e.target.checked)} />
            {t('book.withClaude')}
          </label>
          {withClaude && (
            <label className="check inline">
              <input type="checkbox" checked={batch} onChange={(e) => chooseBatch(e.target.checked)} />
              {t('book.reviewBatch')} <InfoTip text={t('book.reviewBatchTip')} />
            </label>
          )}
          <button className="secondary" disabled={busy} onClick={() => void review()}>
            {running || reviewAction.busy ? t('book.reviewing') : t('book.runReview')}
          </button>
        </div>
      </div>
      <p className="muted">{t('book.reviewIntro')}</p>
      {reviewJob.hint}
      {job && running && (
        <JobProgress
          running
          startedAt={job.started_at}
          done={job.done}
          total={job.total}
          unit={t('planning.unit')}
          steps={steps}
          current={phase}
          repeating={job.phase === 'repeat'}
          onCancel={() => void stop()}
        />
      )}
      {job?.status === 'interrupted' && <p className="hint warn">{t('book.reviewInterrupted')}</p>}
      <ErrorMessage error={reviewError} />
      {report && (
        <div className="stack">
          <p className="muted">{t('book.reviewedAt', { date: fmt.date(report.created_at, 'medium') })}</p>

          <h4>{t('book.continuity')}</h4>
          {report.continuity_error ? (
            <p className="error">{errorText(new ApiError(report.continuity_error.code, report.continuity_error.params ?? {}))}</p>
          ) : report.continuity === null ? (
            <p className="muted">{t('book.continuitySkipped')}</p>
          ) : report.continuity.length === 0 ? (
            <p className="good">{t('book.noFindings')}</p>
          ) : (
            <ul className="issue-list">
              {report.continuity.map((f, i) => (
                <li key={i} className={`issue severity-${f.severity}`}>
                  <div className="issue-head">
                    <span className="badge">{t(`findingCategory.${f.category}`)}</span>
                    <span className="badge">{t(`severity.${f.severity}`)}</span>
                    {f.chapters.map((n) => (
                      <Link key={n} to={chapterLink(n, f.quote)}>
                        {t('chapters.label', { number: n })}
                      </Link>
                    ))}
                  </div>
                  {f.quote && <blockquote>{f.quote}</blockquote>}
                  <span>{f.explanation}</span>
                  {f.suggestion && <span className="muted">→ {f.suggestion}</span>}
                </li>
              ))}
            </ul>
          )}

          {report.plan && (
            <>
              <h4>{t('book.plan')}</h4>
              {report.plan.open_threads.length === 0 && report.plan.open_setups.length === 0 ? (
                <p className="good">{t('book.planClear')}</p>
              ) : (
                <ul className="issue-list">
                  {report.plan.open_threads.map((th) => (
                    <li key={`t${th.id}`} className="issue severity-medium">
                      <div className="issue-head">
                        <span className="badge">{t('findingCategory.open_thread')}</span>
                        <span className="badge">{t(`threadStatus.${th.status}`)}</span>
                      </div>
                      <span>{th.title}</span>
                      {th.description && <span className="muted">{th.description}</span>}
                    </li>
                  ))}
                  {report.plan.open_setups.map((s) => (
                    <li key={`s${s.id}`} className="issue severity-medium">
                      <div className="issue-head">
                        <span className="badge">{t('book.openSetup')}</span>
                        {report.plan?.overdue_setups.some((o) => o.id === s.id) && (
                          <span className="badge warn">{t('book.overdue')}</span>
                        )}
                      </div>
                      <span>{s.description}</span>
                      {s.payoff && <span className="muted">→ {s.payoff}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          <h4>{t('book.checks')}</h4>
          {report.languagetool === 'unavailable' && <p className="hint warn">{t('check.ltUnavailable')}</p>}
          <table className="table">
            <thead>
              <tr>
                <th>{t('book.chapter')}</th>
                <th>{t('book.notes')}</th>
                <th>{t('book.details')}</th>
              </tr>
            </thead>
            <tbody>
              {report.checks.map((c) => (
                <tr key={c.number}>
                  <td>
                    <Link to={chapterLink(c.number)}>
                      {t('chapters.label', { number: c.number })}
                      {c.title && `: ${c.title}`}
                    </Link>
                  </td>
                  <td className={c.total ? '' : 'good'}>{c.total}</td>
                  <td className="muted">
                    {Object.entries(c.counts)
                      .map(([k, n]) => `${t(`issueKind.${k}`)} ${n}`)
                      .join(' · ')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <h4>
            {t('book.drift')} <InfoTip text={t('book.driftTip')} />
          </h4>
          <table className="table">
            <thead>
              <tr>
                <th>{t('book.chapter')}</th>
                <th>{t('metrics.words')}</th>
                <th>{t('book.sentenceMean')}</th>
                <th>{t('metrics.dialogue')}</th>
                <th>{t('book.flags')}</th>
              </tr>
            </thead>
            <tbody>
              {report.drift.map((r) => (
                <tr key={r.number}>
                  <td>
                    <Link to={chapterLink(r.number)}>{t('chapters.label', { number: r.number })}</Link>
                  </td>
                  <td>{fmt.number(r.words)}</td>
                  <td>{fmt.number(r.sentence_length_mean)}</td>
                  <td>{fmt.percent(r.dialogue_ratio)}</td>
                  <td>
                    {r.flags.map((f) => (
                      <span key={f} className="badge warn">
                        {t(`driftFlag.${f}`)}
                      </span>
                    ))}
                    {r.flags.some((f) => f === 'too_short' || f === 'below_min') && (
                      <button className="small secondary" onClick={() => navigate(`${chapterLink(r.number)}?expand=1`)}>
                        {t('lengthLimits.expand')}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <h4>{t('book.repetitions')}</h4>
          {report.repetitions.length === 0 ? (
            <p className="good">{t('book.noRepetitions')}</p>
          ) : (
            <ul className="repetition-list">
              {report.repetitions.map((r) => (
                <li key={r.phrase}>
                  <span>„{r.phrase}{r.continues && ' …'}“</span>
                  <span className="muted">
                    {t('book.repetitionCount', { n: r.total })}:{' '}
                    {r.chapters.map((n, i) => (
                      <span key={n}>
                        {i > 0 && ', '}
                        <Link to={chapterLink(n, r.phrase)}>{n}</Link>
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
