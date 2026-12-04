import { useTranslation } from 'react-i18next'
import { Check, Star, X } from 'lucide-react'
import type { AutopilotRound, AutopilotRun } from '../autopilotApi'
import { useMoney } from './useCosts'
import '../styles/autopilot.css'

function seconds(round: AutopilotRound) {
  if (!round.started_at || !round.finished_at) return null
  return Math.max(0, Math.round((Date.parse(round.finished_at) - Date.parse(round.started_at)) / 1000))
}

function duration(s: number) {
  return s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} min` : `${s} s`
}

type Props = {
  run: AutopilotRun
  selected: number | null
  onSelect: (index: number) => void
}

/** M27: the run as a row of nodes: draft or start text, each round, and how it ended. */
export default function AutopilotTimeline({ run, selected, onSelect }: Props) {
  const { t } = useTranslation()
  const money = useMoney()
  const running = run.status === 'running'
  const drafting = running && run.step === 'draft'
  const last = run.rounds.length - 1

  return (
    <ol className="ap-timeline" aria-label={t('autopilot.timeline.label')}>
      <li className={`ap-node ap-start${drafting ? ' active' : ''}`}>
        <span className="ap-dot" aria-hidden />
        <span className="ap-title">
          {run.draft_cost_usd > 0 || drafting ? t('autopilot.timeline.draft') : t('autopilot.timeline.start')}
        </span>
        <span className="ap-meta">
          {run.start_version != null && t('autopilot.timeline.version', { n: run.start_version })}
          {run.draft_cost_usd > 0 && ` · ${money(run.draft_cost_usd)}`}
        </span>
      </li>
      {run.rounds.map((round, i) => {
        const checked = round.gates.filter((g) => !g.skipped)
        const passed = checked.filter((g) => g.passed).length
        const ok = checked.length > 0 && passed === checked.length
        const active = running && i === last
        const s = seconds(round)
        const classes = ['ap-node', ok ? 'ok' : checked.length ? 'bad' : '', active ? 'active' : '', selected === round.index ? 'selected' : '']
        return (
          <li key={round.index} className={classes.filter(Boolean).join(' ')}>
            <button type="button" className="ap-hit" onClick={() => onSelect(round.index)} aria-pressed={selected === round.index}>
              <span className="ap-dot" aria-hidden>
                {!active && (ok ? <Check size={12} /> : checked.length ? <X size={12} /> : null)}
              </span>
              <span className="ap-title">
                {t('autopilot.timeline.round', { n: round.index })}
                {run.best_round === round.index && !running && (
                  <Star size={12} className="ap-best" aria-label={t('autopilot.timeline.best')} />
                )}
              </span>
              <span className="ap-meta">
                {active
                  ? t(`autopilot.step.${run.step}`)
                  : t('autopilot.timeline.gates', { passed, total: checked.length })}
              </span>
              <span className="ap-meta">
                {money(round.cost_delta_usd || 0)}
                {s !== null && !active && ` · ${duration(s)}`}
              </span>
            </button>
          </li>
        )
      })}
      <li className={`ap-node ap-end${running ? ' pending' : run.stop_reason === 'passed' ? ' ok' : ' bad'}`}>
        <span className="ap-dot" aria-hidden />
        <span className="ap-title">{running ? t('autopilot.timeline.running') : t(`autopilot.stop.${run.stop_reason ?? run.status}`)}</span>
        {!running && <span className="ap-meta">{money(run.cost_usd)}</span>}
      </li>
    </ol>
  )
}
