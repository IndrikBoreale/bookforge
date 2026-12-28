import { useTranslation } from 'react-i18next'
import { storedError } from '../api'
import { craftApi } from '../craftApi'
import { isServerJobRunning } from '../jobsApi'
import { useJob } from '../useJob'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'
import JobProgress from './ui/JobProgress'

// The batch is polled every 30 seconds on the server; the page only follows the job
const POLL_MS = 5000

/** Editorial comments for every chapter with a missing or stale one, over the Batch API (#304). */
export default function CraftBatchSection({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const craftJob = useJob({
    load: () => craftApi.batchJob(slug),
    deps: [slug],
    isRunning: isServerJobRunning,
    ms: POLL_MS,
    cost: { slug, action: 'craft_batch' },
  })
  const { job, running, busy } = craftJob
  const jobError = job?.error ? storedError(job.error) : null

  async function stop() {
    const stopped = await craftJob.run(() => craftApi.cancelBatchJob(slug))
    if (stopped) craftJob.setJob(stopped)
  }

  const steps = (['batch', 'store'] as const).map((key) => ({ key, label: t(`craft.batch.steps.${key}`) }))

  return (
    <section className="card stack">
      <div className="row spread">
        <h3>
          {t('craft.batch.heading')} <InfoTip text={t('craft.batch.tip')} />
        </h3>
        <button
          className="secondary"
          disabled={running || busy}
          onClick={() => void craftJob.start(() => craftApi.startBatchJob(slug), craftJob.setJob)}
        >
          {running || busy ? t('craft.batch.running') : t('craft.batch.run')}
        </button>
      </div>
      <p className="muted">{t('craft.batch.intro')}</p>
      {craftJob.hint}
      {job && running && (
        <JobProgress
          running
          startedAt={job.started_at}
          done={job.done}
          total={job.total}
          unit={t('craft.batch.unit')}
          steps={steps}
          current={job.phase === 'repeat' ? 'batch' : job.phase}
          repeating={job.phase === 'repeat'}
          onCancel={() => void stop()}
        />
      )}
      {job?.status === 'done' && <p className="good">{t('craft.batch.done', { done: job.done, total: job.total })}</p>}
      {job?.status === 'interrupted' && <p className="hint warn">{t('craft.batch.interrupted')}</p>}
      <ErrorMessage error={[...craftJob.error, jobError]} />
    </section>
  )
}
