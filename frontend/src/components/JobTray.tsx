import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Activity, X } from 'lucide-react'
import { storedError } from '../api'
import { jobsApi, type Job } from '../jobsApi'
import { isRunning, isWaiting, useJobs } from '../useJobs'
import JobTitle from './JobTitle'
import JobTrayWaiting from './JobTrayWaiting'
import QueueHeld from './QueueHeld'
import InfoTip from './ui/InfoTip'
import JobProgress from './ui/JobProgress'
import { useErrorText } from './useErrorText'
import '../styles/jobs.css'

/** Translated step of a job, using each feature's own labels. */
function usePhaseLabel() {
  const { t } = useTranslation()
  return (job: Job) => {
    if (!job.phase) return ''
    if (job.phase === 'repeat') return t('ui.job.phaseRepeat')
    const key = {
      autopilot: job.status === 'running' ? `autopilot.step.${job.phase}` : `autopilot.stop.${job.phase}`,
      beta_readers: `betaReaders.phase.${job.phase}`,
      retrain: `retrain.run.phase.${job.phase}`,
      writing: `writingInsight.phases.${job.phase}`,
    }[job.kind as string]
    return key ? t(key, { defaultValue: job.phase }) : job.phase
  }
}

/** M27, M35: what runs and waits in the background across projects, in the sidebar; hidden when there is nothing. */
export default function JobTray() {
  const { t } = useTranslation()
  const phaseLabel = usePhaseLabel()
  const errorText = useErrorText()
  const [open, setOpen] = useState(false)
  const { list, jobs, reload, show } = useJobs()

  if (!jobs.length) return null
  const active = jobs.filter(isRunning)
  const ended = jobs.filter((j) => !isRunning(j) && !isWaiting(j))
  const running = active.length
  const waiting = jobs.filter(isWaiting).length
  const label =
    running && waiting
      ? t('ui.job.mixedTray', { running, waiting })
      : waiting
        ? t('ui.job.waitingTray', { count: waiting })
        : t('ui.job.tray', { count: running })
  const close = () => setOpen(false)

  async function cancel(job: Job) {
    if (!confirm(t('ui.job.confirmCancel'))) return
    try {
      await jobsApi.cancel(job)
    } finally {
      void reload()
    }
  }

  // If it fails, the entry stays and can be dismissed again
  const dismiss = (id: number) => void jobsApi.remove(id).then(show, () => void reload())

  return (
    <div className="job-tray">
      <button
        className={`job-tray-toggle${running ? ' busy' : ''}${list?.held ? ' held' : ''}`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        title={list?.held ? `${label}. ${t('queue.held')}` : label}
      >
        <Activity size={16} aria-hidden />
        <span className="side-label">{label}</span>
        {running + waiting > 0 && <span className="job-count">{running + waiting}</span>}
      </button>
      {open && (
        <div className="job-list">
          <h3>
            {t('ui.job.listLabel')} <InfoTip text={t('ui.job.tip')} />
          </h3>
          {list?.held && <QueueHeld reason={list.held} />}
          {active.length > 0 && (
            <ul className="job-group" aria-label={t('ui.job.status.running')}>
              {active.map((job) => (
                <li key={job.id} className="job-item running">
                  <JobTitle job={job} onOpen={close} />
                  {job.phase && <span className="job-state muted">{phaseLabel(job)}</span>}
                  <JobProgress
                    compact
                    running
                    startedAt={job.started_at}
                    done={job.done}
                    total={job.total}
                    etaSeconds={job.eta_seconds}
                    onCancel={job.cancel_path ? () => void cancel(job) : undefined}
                  />
                </li>
              ))}
            </ul>
          )}
          <JobTrayWaiting onOpen={close} />
          {ended.length > 0 && (
            <ul className="job-group" aria-label={t('ui.job.listLabel')}>
              {ended.map((job) => (
                <li key={job.id} className={`job-item ${job.status}`}>
                  <span className="job-ended">
                    <JobTitle job={job} onOpen={close} />
                    {job.queue_id !== null && (
                      <button type="button" className="small secondary" title={t('queue.dismiss')} aria-label={`${t('queue.dismiss')}: ${[t(`ui.job.kind.${job.kind}`), job.project_title].filter(Boolean).join(' · ')}`} onClick={() => dismiss(job.queue_id!)}>
                        <X size={14} aria-hidden />
                      </button>
                    )}
                  </span>
                  <span className="job-state muted">
                    {t(`ui.job.status.${job.status}`)}
                    {job.phase && job.kind === 'autopilot' ? ` · ${phaseLabel(job)}` : ''}
                    {job.error ? `: ${errorText(storedError(job.error))}` : ''}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
