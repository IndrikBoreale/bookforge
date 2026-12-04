import { useTranslation } from 'react-i18next'
import type { AutopilotRound } from '../autopilotApi'
import { useFormat } from '../useFormat'
import '../styles/autopilot.css'

const W = 160
const H = 56
const PAD = 8

type Props = {
  rounds: AutopilotRound[]
  selected: number | null
}

/** M27: one small chart per quality gate: its value over the rounds against the limit (dashed). */
export default function AutopilotGateChart({ rounds, selected }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const keys = [...new Set(rounds.flatMap((r) => r.gates.filter((g) => !g.skipped).map((g) => g.key)))]
  if (!keys.length) return null

  return (
    <div className="ap-gates">
      {keys.map((key) => {
        const points = rounds.map((r) => ({ round: r.index, gate: r.gates.find((g) => g.key === key && !g.skipped) }))
        const values = points.flatMap((p) => (p.gate ? [p.gate.value, p.gate.limit] : []))
        const max = Math.max(...values, 1)
        const min = Math.min(...values, 0)
        const span = max - min || 1
        const x = (i: number) => PAD + (rounds.length > 1 ? (i * (W - 2 * PAD)) / (rounds.length - 1) : (W - 2 * PAD) / 2)
        const y = (v: number) => H - PAD - ((v - min) / span) * (H - 2 * PAD)
        const limit = points.find((p) => p.gate)?.gate?.limit ?? 0
        const line = points
          .map((p, i) => (p.gate ? `${x(i)},${y(p.gate.value)}` : null))
          .filter(Boolean)
          .join(' ')
        const latest = [...points].reverse().find((p) => p.gate)?.gate
        return (
          <figure key={key} className={`ap-gate${latest?.passed ? ' ok' : ' bad'}`}>
            <figcaption>
              <span title={t(`autopilot.gates.${key}`)}>{t(`autopilot.gates.${key}`)}</span>
              <span className="muted num">
                {latest ? fmt.number(latest.value, 2) : '–'} / {fmt.number(limit, 2)}
              </span>
            </figcaption>
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t('autopilot.timeline.gateChart', { gate: t(`autopilot.gates.${key}`) })}>
              <line className="ap-limit" x1={PAD} x2={W - PAD} y1={y(limit)} y2={y(limit)} />
              {line && <polyline className="ap-line" points={line} />}
              {points.map((p, i) =>
                p.gate ? (
                  <circle
                    key={p.round}
                    cx={x(i)}
                    cy={y(p.gate.value)}
                    r={selected === p.round ? 4.5 : 3}
                    className={`${p.gate.passed ? 'ap-pass' : 'ap-fail'}${selected === p.round ? ' selected' : ''}`}
                  >
                    <title>{`${t('autopilot.timeline.round', { n: p.round })}: ${fmt.number(p.gate.value, 2)}`}</title>
                  </circle>
                ) : null,
              )}
            </svg>
          </figure>
        )
      })}
    </div>
  )
}
