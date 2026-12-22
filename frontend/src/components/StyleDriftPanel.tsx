import { useTranslation } from 'react-i18next'
import type { DriftAxis, ParagraphScore } from '../styleApi'
import { useFormat } from '../useFormat'
import InfoTip from './ui/InfoTip'
import { DRIFT_FAR, DRIFT_SHOWN } from './useStyleDrift'

const AXES: DriftAxis[] = ['sentence_length', 'long_sentences', 'paragraph_length', 'dialogue', 'word_choice']
// Wide enough for the axis labels left and right of the chart
const W = 270
const H = 160
const C = W / 2
const CY = H / 2 + 4
const R = 52
const LABEL_R = R + 14
// Shares are shown as percentages, lengths as word counts
const SHARES: DriftAxis[] = ['long_sentences', 'dialogue']

function point(axis: number, radius: number): [number, number] {
  const angle = -Math.PI / 2 + (axis * 2 * Math.PI) / AXES.length
  return [C + radius * Math.cos(angle), CY + radius * Math.sin(angle)]
}

function ring(scale: number) {
  return AXES.map((_, i) => point(i, R * scale).join(',')).join(' ')
}

/** M28: how the paragraph at the cursor deviates from the style profile, per axis (0 = as the profile). */
export default function StyleDriftPanel({ paragraph }: { paragraph: ParagraphScore | null }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  if (!paragraph) return (
      <p className="muted drift-panel">
        {t('editorInsight.drift.pick')} <InfoTip text={t('editorInsight.drift.tip')} />
      </p>
    )
  const shape = AXES.map((a, i) => point(i, R * Math.max(0.04, paragraph.axes[a] ?? 0)).join(',')).join(' ')
  const level = paragraph.score >= DRIFT_FAR ? 'far' : paragraph.score >= DRIFT_SHOWN ? 'some' : 'close'
  const show = (axis: DriftAxis, v: number) => (SHARES.includes(axis) ? fmt.percent(v) : fmt.number(v, 1))

  return (
    <div className={`drift-panel row drift-${level}`}>
      <svg viewBox={`0 0 ${W} ${H}`} className="drift-radar" role="img" aria-label={t('editorInsight.drift.chart')}>
        {[1 / 3, 2 / 3, 1].map((s) => (
          <polygon key={s} className="drift-ring" points={ring(s)} />
        ))}
        {AXES.map((a, i) => {
          const [x, y] = point(i, R)
          const [lx, ly] = point(i, LABEL_R)
          const anchor = Math.abs(lx - C) < 4 ? 'middle' : lx < C ? 'end' : 'start'
          return (
            <g key={a}>
              <line className="drift-spoke" x1={C} y1={CY} x2={x} y2={y} />
              <text x={lx} y={ly} textAnchor={anchor} dominantBaseline="middle">
                {t(`editorInsight.drift.axis.${a}`)}
              </text>
            </g>
          )
        })}
        <polygon className="drift-shape" points={shape} />
      </svg>
      <div className="stack">
        <strong>{t(`editorInsight.drift.level.${level}`)}</strong>
        {paragraph.reasons.length > 0 && (
          <ul className="drift-reasons">
            {paragraph.reasons.map((r) => (
              <li key={r.axis}>
                {r.axis === 'word_choice'
                  ? t(`editorInsight.drift.reason.${r.value ? 'repeated' : 'forbidden'}`, { word: r.word, count: r.value })
                  : t(`editorInsight.drift.reason.${r.axis}`, { value: show(r.axis, r.value), expected: show(r.axis, r.expected) })}
              </li>
            ))}
          </ul>
        )}
        <small className="muted">{t('editorInsight.drift.about')}</small>
      </div>
    </div>
  )
}
