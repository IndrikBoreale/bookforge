import { useTranslation } from 'react-i18next'
import { type CraftOverview } from '../craftApi'
import '../styles/craft.css'

export default function PacingChart({ data }: { data: CraftOverview }) {
  const { t } = useTranslation()
  const segments = data.metrics.segments
  const scenes = data.metrics.scenes
  const tension = new Map((data.review?.scenes ?? []).map((s) => [s.index, s.tension]))
  if (segments.length === 0) return null
  const width = 600
  const height = 160
  const pad = { left: 32, right: 32, top: 12, bottom: 24 }
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const total = Math.max(1, data.metrics.word_count)
  const maxLen = Math.max(10, ...segments.map((s) => s.sentence_length_mean))
  // Segments and scenes share one x axis: position in the chapter by word count.
  const centers = (counts: number[]) =>
    counts.map((n, i) => pad.left + ((counts.slice(0, i).reduce((a, b) => a + b, 0) + n / 2) / total) * innerW)
  const segX = centers(segments.map((s) => s.word_count))
  const barW = Math.max(4, innerW / segments.length - 4)
  const y = (v: number, max: number) => pad.top + innerH - (v / max) * innerH
  const line = segments.map((s, i) => `${segX[i].toFixed(1)},${y(s.sentence_length_mean, maxLen).toFixed(1)}`).join(' ')
  const sceneX = centers(scenes.map((s) => s.word_count))
  const tensionPoints = scenes
    .map((s, i) => (tension.has(s.index) ? `${sceneX[i].toFixed(1)},${y(tension.get(s.index)!, 10).toFixed(1)}` : null))
    .filter(Boolean)
    .join(' ')

  return (
    <figure className="craft-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t('craft.chart.title')}>
        <line x1={pad.left} x2={width - pad.right} y1={pad.top + innerH} y2={pad.top + innerH} className="axis" />
        {segments.map((s, i) => (
          <rect
            key={s.index}
            className="dialogue-bar"
            x={segX[i] - barW / 2}
            width={barW}
            y={y(s.dialogue_ratio, 1)}
            height={pad.top + innerH - y(s.dialogue_ratio, 1)}
          >
            <title>{t('craft.chart.segmentTip', { n: s.index, len: s.sentence_length_mean.toFixed(1), dialogue: Math.round(s.dialogue_ratio * 100) })}</title>
          </rect>
        ))}
        <polyline className="pace-line" points={line} />
        {segments.map((s, i) => (
          <circle key={s.index} className="pace-dot" cx={segX[i]} cy={y(s.sentence_length_mean, maxLen)} r={3} />
        ))}
        {tensionPoints && <polyline className="tension-line" points={tensionPoints} />}
        {scenes.map((s, i) =>
          tension.has(s.index) ? (
            <circle key={s.index} className="tension-dot" cx={sceneX[i]} cy={y(tension.get(s.index)!, 10)} r={4}>
              <title>{t('craft.chart.sceneTip', { n: s.index, tension: tension.get(s.index) })}</title>
            </circle>
          ) : null,
        )}
        {scenes.map((s, i) => (
          <text key={s.index} x={sceneX[i]} y={height - 6} textAnchor="middle" className="scene-label">
            {t('craft.scene', { n: s.index })}
          </text>
        ))}
        <text x={4} y={pad.top + 8} className="axis-label">{Math.round(maxLen)}</text>
        {tensionPoints && <text x={width - 4} y={pad.top + 8} textAnchor="end" className="axis-label">10</text>}
      </svg>
      <figcaption className="legend">
        <span className="key pace">{t('craft.chart.pace')}</span>
        <span className="key dialogue">{t('craft.chart.dialogue')}</span>
        {tensionPoints && <span className="key tension">{t('craft.chart.tension')}</span>}
      </figcaption>
    </figure>
  )
}
