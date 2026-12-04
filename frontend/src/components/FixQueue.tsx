import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { autofixApi, type FixJob, type ProposeAllResult } from '../autofixApi'
import { useAction, useApiData, usePolling } from '../useApi'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import IssueBadges from './IssueBadges'
import { useFormat } from '../useFormat'
import JobProgress from './ui/JobProgress'

const POLL_MS = 30_000

type Props = {
  slug: string
  /** Changes after every whole-book review, so the queue reloads */
  refreshKey: number
}

/** "Fixes" queue in the Book tab (M20): open findings, their proposal status, "Propose all". */
export default function FixQueue({ slug, refreshKey }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data: queue, reload, error: loadError } = useApiData(() => autofixApi.queue(slug), [slug, refreshKey])
  const { run: act, busy, error } = useAction()
  const [result, setResult] = useState<ProposeAllResult | null>(null)
  const running = queue?.job?.status === 'in_progress'
  const count = queue?.candidates.length ?? 0
  const cost = useCostEstimate(slug, 'autofix', undefined, count > 0 && !running)

  // Poll the batch while it runs; the queue reloads once it has ended
  const pollError = usePolling(running, async () => {
    const job = await autofixApi.job(slug)
    if (job?.status === 'ended') await reload()
  }, POLL_MS)

  async function proposeAll() {
    if (!cost.confirmBudget()) return
    const outcome = await act(() => autofixApi.proposeAll(slug))
    setResult(outcome ?? null)
    await reload()
  }

  if (!queue) return <ErrorMessage error={loadError} />

  const base = `/projects/${encodeURIComponent(slug)}`

  return (
    <section className="card stack">
      <div className="row spread">
        <h3>{t('autofix.queue.title')}</h3>
        {count > 0 && (
          <button
            className="secondary"
            disabled={busy || running}
            onClick={() => void proposeAll()}
          >
            {busy ? t('autofix.queue.proposing') : t('autofix.queue.proposeAll', { n: count })}
          </button>
        )}
      </div>
      <p className="muted">{t('autofix.queue.intro', { n: queue.batch_from })}</p>
      {!running && cost.hint}
      <ErrorMessage error={[error, pollError, loadError]} />
      {result && result.mode === 'immediate' && (
        <p className="muted">
          {t('autofix.queue.proposed', { n: result.proposed.length })}
          {Object.keys(result.failed).length > 0 && ` ${t('autofix.queue.failed', { n: Object.keys(result.failed).length })}`}
        </p>
      )}
      {queue.job && <JobStatus job={queue.job} format={(d) => fmt.date(d)} />}
      {queue.items.length === 0 ? (
        <p className="good">{t('autofix.queue.empty')}</p>
      ) : (
        <ul className="issue-list">
          {queue.items.map((item) => {
            const status = item.queued ? 'queued' : (item.fix_status ?? 'open')
            return (
              <li key={item.issue_id} className={`issue severity-${item.severity}`}>
                <div className="issue-head">
                  <IssueBadges category={item.category} severity={item.severity} source={item.source} />
                  <span className={`badge fix-${status}`}>
                    {item.queued || !item.fix_status ? t(`autofix.queue.${status}`) : t(`autofix.status.${status}`)}
                  </span>
                  {item.chapters.map((n) => (
                    <Link key={n} to={`${base}/chapters/${n}`}>
                      {t('chapters.label', { number: n })}
                    </Link>
                  ))}
                </div>
                <span>{item.explanation}</span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

function JobStatus({ job, format }: { job: FixJob; format: (date: string) => string }) {
  const { t } = useTranslation()
  if (job.status === 'in_progress') {
    const states = Object.values(job.states)
    return (
      <div className="stack">
        <p className="hint">{t('autofix.queue.batchRunning', { date: format(job.created_at) })}</p>
        <JobProgress running startedAt={job.created_at} done={states.filter((s) => s !== 'pending').length} total={states.length} />
      </div>
    )
  }
  const states = Object.values(job.states)
  const n = (s: string) => states.filter((x) => x === s).length
  return (
    <p className="muted">
      {t('autofix.queue.batchEnded', {
        date: format(job.finished_at ?? job.created_at),
        done: n('done'),
        failed: n('failed'),
        skipped: n('skipped'),
      })}
    </p>
  )
}
