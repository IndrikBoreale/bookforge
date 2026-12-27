import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import '../../styles/jobs.css'

type Step = { key: string; label: string }

type Props = {
  running: boolean
  /** ISO start time; elapsed time counts from here */
  startedAt: string
  done?: number
  total?: number
  /** Unit of done/total, e.g. "Kapitel"; percent when total is 100 and no unit is given */
  unit?: string
  /** Seconds left from the server; when missing, estimated from done/total and the elapsed time */
  etaSeconds?: number | null
  steps?: Step[]
  current?: string | null
  /** Extra line under the bar (counts, errors) */
  detail?: ReactNode
  /** Parts of a batch that Claude declined are being asked again, which can take minutes */
  repeating?: boolean
  onCancel?: () => void
  cancelLabel?: string
  compact?: boolean
}

function clock(seconds: number) {
  const s = Math.max(0, Math.round(seconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  return h ? `${h}:${String(m).padStart(2, '0')} h` : m ? `${m}:${String(s % 60).padStart(2, '0')} min` : `${s} s`
}

/** M27: progress of a long-running job: optional phase steps, a bar, elapsed time, time left, cancel. */
export default function JobProgress({
  running, startedAt, done = 0, total = 0, unit, etaSeconds, steps, current, detail, repeating, onCancel, cancelLabel, compact,
}: Props) {
  const { t } = useTranslation()
  const [now, setNow] = useState(() => Date.now())
  // The server's estimate is for the moment it was fetched; count it down from there
  const [etaBase] = useState(() => ({ at: Date.now() }))
  useEffect(() => {
    if (!running) return
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [running])

  const elapsed = (now - Date.parse(startedAt)) / 1000
  const share = total > 0 ? Math.min(1, done / total) : 0
  let left: number | null = null
  if (running && etaSeconds != null) left = Math.max(0, etaSeconds - (now - etaBase.at) / 1000)
  else if (running && done > 0 && total > done) left = (elapsed / done) * (total - done)
  const index = steps && current ? steps.findIndex((s) => s.key === current) : -1

  return (
    <div className={`job-progress${compact ? ' compact' : ''}${running ? ' running' : ''}`}>
      {steps && steps.length > 0 && (
        <ol className="job-steps">
          {steps.map((step, i) => {
            const state = i < index || (!running && index >= 0) ? 'done' : i === index ? 'active' : ''
            return (
              <li key={step.key} className={state}>
                <span className="job-step-dot" aria-hidden>{state === 'done' && <Check size={10} />}</span>
                {step.label}
              </li>
            )
          })}
        </ol>
      )}
      {total > 0 && (
        <div className="job-bar">
          <span
            className={`meter${running && done === 0 ? ' indeterminate' : ''}`}
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={done}
          >
            <span style={{ width: `${share * 100}%` }} />
          </span>
          <span className="muted num">
            {total === 100 && !unit ? `${done} %` : `${done} / ${total}${unit ? ` ${unit}` : ''}`}
          </span>
        </div>
      )}
      <div className="job-times muted">
        {running ? (
          <>
            <span>{t('ui.job.elapsed', { time: clock(elapsed) })}</span>
            {left !== null && <span>{t('ui.job.left', { time: clock(left) })}</span>}
          </>
        ) : null}
        {onCancel && running && (
          <button className="small danger" onClick={onCancel}>
            {cancelLabel ?? t('ui.job.cancel')}
          </button>
        )}
      </div>
      {repeating && <p className="hint">{t('ui.job.repeating')}</p>}
      {detail}
    </div>
  )
}
