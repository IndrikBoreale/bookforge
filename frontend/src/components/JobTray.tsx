import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Activity } from 'lucide-react'
import { jobsApi, type Job } from '../jobsApi'
import JobProgress from './ui/JobProgress'
import '../styles/jobs.css'

const FAST_MS = 5000 // while something runs
const SLOW_MS = 30000

/** Translated step of a job, using each feature's own labels. */
function usePhaseLabel() {
  const { t } = useTranslation()
  return (job: Job) => {
    if (!job.phase) return ''
    const key = {
      autopilot: job.status === 'running' ? `autopilot.step.${job.phase}` : `autopilot.stop.${job.phase}`,
      beta_readers: `betaReaders.phase.${job.phase}`,
      retrain: `retrain.run.phase.${job.phase}`,
    }[job.kind as string]
    return key ? t(key, { defaultValue: job.phase }) : job.phase
  }
}

/** M27: what runs in the background across projects, in the sidebar; hidden when nothing runs. */
export default function JobTray() {
  const { t } = useTranslation()
  const phaseLabel = usePhaseLabel()
  const [jobs, setJobs] = useState<Job[]>([])
  const [open, setOpen] = useState(false)
  const timer = useRef<number | undefined>(undefined)

  const reload = useRef<() => void>(() => undefined)

  useEffect(() => {
    let stopped = false
    async function tick() {
      window.clearTimeout(timer.current)
      let next = SLOW_MS
      try {
        const list = (await jobsApi.list()).jobs
        if (stopped) return
        setJobs(list)
        if (list.some((j) => j.status === 'running')) next = FAST_MS
      } catch {
        // The tray is only a hint; try again later
      }
      if (!stopped) timer.current = window.setTimeout(() => void tick(), next)
    }
    reload.current = () => void tick()
    void tick()
    return () => {
      stopped = true
      window.clearTimeout(timer.current)
    }
  }, [])

  if (!jobs.length) return null
  const running = jobs.filter((j) => j.status === 'running').length

  async function cancel(job: Job) {
    if (!confirm(t('ui.job.confirmCancel'))) return
    try {
      await jobsApi.cancel(job)
    } finally {
      reload.current()
    }
  }

  return (
    <div className="job-tray">
      <button
        className={`job-tray-toggle${running ? ' busy' : ''}`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        title={t('ui.job.tray', { count: running })}
      >
        <Activity size={16} aria-hidden />
        <span className="side-label">{t('ui.job.tray', { count: running })}</span>
        {running > 0 && <span className="job-count">{running}</span>}
      </button>
      {open && (
        <ul className="job-list" aria-label={t('ui.job.listLabel')}>
          {jobs.map((job) => (
            <li key={job.id} className={`job-item ${job.status}`}>
              <Link to={job.link} className="job-title" onClick={() => setOpen(false)}>
                <strong>{t(`ui.job.kind.${job.kind}`)}</strong>
                {job.project_title && <span className="muted"> · {job.project_title}</span>}
                {job.chapter != null && <span className="muted"> · {t('ui.job.chapter', { n: job.chapter })}</span>}
              </Link>
              <span className="job-state muted">
                {job.status === 'running' ? phaseLabel(job) : t(`ui.job.status.${job.status}`)}
                {job.status !== 'running' && job.phase && job.kind === 'autopilot' ? ` · ${phaseLabel(job)}` : ''}
              </span>
              {job.status === 'running' && (
                <JobProgress
                  compact
                  running
                  startedAt={job.started_at}
                  done={job.done}
                  total={job.total}
                  etaSeconds={job.eta_seconds}
                  onCancel={job.cancel_path ? () => void cancel(job) : undefined}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
