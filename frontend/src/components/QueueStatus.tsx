import { useTranslation } from 'react-i18next'
import type { QueuedJob } from '../useQueuedJob'
import { useJobs } from '../useJobs'
import { ErrorMessage } from './ErrorMessage'
import QueueHeld from './QueueHeld'
import InfoTip from './ui/InfoTip'
import JobProgress from './ui/JobProgress'

/** On the page of a queued task: its place, that it runs, or why it ended without a result.
 * `locks`: the page locks what the result replaces. */
export default function QueueStatus({ task, locks }: { task: QueuedJob; locks?: boolean }) {
  const { t } = useTranslation()
  const { list } = useJobs()
  const { job, waiting, running } = task
  return (
    <>
      {job && waiting && (
        <div className="hint queue-status">
          <div className="row spread">
            <span>
              <span role="status">{t('queue.waiting', { place: job.place })}</span> <InfoTip text={t('queue.waitingTip')} />
            </span>
            <button type="button" className="small secondary" title={t('queue.remove')} onClick={task.remove}>
              {t('queue.removeButton')}
            </button>
          </div>
          {locks && <p>{t('queue.locked')}</p>}
        </div>
      )}
      {waiting && list?.held && <QueueHeld reason={list.held} />}
      {job && running && (
        <div className="hint queue-status">
          <p role="status">{t('queue.running')}</p>
          <JobProgress compact running startedAt={job.started_at} etaSeconds={job.eta_seconds} />
          {locks && <p>{t('queue.locked')}</p>}
        </div>
      )}
      {job?.status === 'interrupted' && <p className="hint warn">{t('queue.interrupted')}</p>}
      {task.offered && (
        <div className="hint warn queue-status">
          <p role="status">{t('queue.offered')}</p>
          <button type="button" className="small" title={t('queue.loadTip')} onClick={() => void task.load()}>
            {t('queue.load')}
          </button>
        </div>
      )}
      <ErrorMessage error={task.error} />
    </>
  )
}
