import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { autofixApi, isFixJobRunning, type FixJob, type ProposeAllResult } from '../autofixApi'
import { useAnchor } from '../useAnchor'
import { useJob } from '../useJob'
import { ErrorMessage } from './ErrorMessage'
import IssueBadges from './IssueBadges'
import { useFormat } from '../useFormat'
import JobProgress from './ui/JobProgress'
import InfoTip from './ui/InfoTip'

const POLL_MS = 30_000

type Props = {
  slug: string
  /** Changes after every whole-book review, so the queue reloads */
  refreshKey: number
}

/** "Fixes" queue on the page of the whole book (M20): open findings, their proposal status, "Propose all". */
export default function FixQueue({ slug, refreshKey }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const anchor = useAnchor('fixes')
  const [result, setResult] = useState<ProposeAllResult | null>(null)
  const { job: queue, reload, running, start, busy, hint, error } = useJob({
    load: () => autofixApi.queue(slug),
    deps: [slug, refreshKey],
    isRunning: (q) => isFixJobRunning(q.job),
    ms: POLL_MS,
    // Poll the batch while it runs; the queue reloads once there is something new to show
    tick: async () => {
      const job = await autofixApi.job(slug)
      if (job && (!isFixJobRunning(job) || job.counts.repeating)) await reload()
    },
    cost: { slug, action: 'autofix', enabled: (q) => q.candidates.length > 0 },
  })

  async function proposeAll() {
    setResult((await start(() => autofixApi.proposeAll(slug))) ?? null)
  }

  const count = queue?.candidates.length ?? 0
  if (!queue) return <ErrorMessage error={error} />

  const base = `/projects/${encodeURIComponent(slug)}`

  return (
    <section className="card stack" {...anchor}>
      <div className="row spread">
        <h3>
          {t('autofix.queue.title')} <InfoTip text={t('autofix.queue.tip', { n: queue.batch_from })} />
        </h3>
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
      <p className="muted">{t('autofix.queue.intro')}</p>
      {hint}
      <ErrorMessage error={error} />
      {result && result.mode === 'immediate' && (
        <p className="muted">
          {t('autofix.queue.proposed', { n: result.proposed.length })}
          {Object.keys(result.failed).length > 0 && ` ${t('autofix.queue.failed', { n: Object.keys(result.failed).length })}`}
        </p>
      )}
      {queue.job && <JobStatus job={queue.job} canRepeat={count > 0} format={(d) => fmt.date(d)} />}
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

/** `canRepeat`: "Propose all" is there, so a lost batch can be asked for again. */
function JobStatus({ job, canRepeat, format }: { job: FixJob; canRepeat: boolean; format: (date: string) => string }) {
  const { t } = useTranslation()
  if (job.status === 'in_progress') {
    const states = Object.values(job.states)
    return (
      <div className="stack">
        <p className="hint">{t('autofix.queue.batchRunning', { date: format(job.created_at) })}</p>
        <JobProgress
          running
          startedAt={job.created_at}
          done={states.filter((s) => s !== 'pending').length}
          total={states.length}
          repeating={!!job.counts.repeating}
        />
      </div>
    )
  }
  const states = Object.values(job.states)
  const n = (s: string) => states.filter((x) => x === s).length
  if (job.status === 'failed' && canRepeat)
    return <p className="error">{t('autofix.queue.batchLost', { date: format(job.finished_at ?? job.created_at) })}</p>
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
