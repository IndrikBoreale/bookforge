import { useTranslation } from 'react-i18next'
import type { PersonaCurve } from '../betaReadersApi'

const WIDTH = 640
const HEIGHT = 220
const PAD = { top: 12, right: 12, bottom: 24, left: 28 }

/** Engagement curve (M21): one line per persona over the chapters, stop points marked. */
export default function BetaEngagementChart({ curves, chapters }: { curves: PersonaCurve[]; chapters: number[] }) {
  const { t } = useTranslation()
  if (chapters.length === 0) return null
  const innerW = WIDTH - PAD.left - PAD.right
  const innerH = HEIGHT - PAD.top - PAD.bottom
  const step = chapters.length > 1 ? innerW / (chapters.length - 1) : 0
  const x = (chapter: number) => PAD.left + (chapters.length > 1 ? chapters.indexOf(chapter) * step : innerW / 2)
  const y = (engagement: number) => PAD.top + innerH - ((engagement - 1) / 9) * innerH

  return (
    <figure className="beta-chart">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={t('betaReaders.report.curve')}>
        {[1, 5, 10].map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={WIDTH - PAD.right} y1={y(v)} y2={y(v)} className="grid" />
            <text x={PAD.left - 6} y={y(v) + 4} textAnchor="end" className="axis-label">
              {v}
            </text>
          </g>
        ))}
        {chapters.map((n) => (
          <text key={n} x={x(n)} y={HEIGHT - 6} textAnchor="middle" className="axis-label">
            {n}
          </text>
        ))}
        {curves.map((curve, i) => (
          <g key={curve.persona_id} className={`series series-${i % 5}`}>
            <polyline points={curve.points.map((p) => `${x(p.chapter).toFixed(1)},${y(p.engagement).toFixed(1)}`).join(' ')} />
            {curve.points.map((p) => (
              <circle
                key={p.chapter}
                cx={x(p.chapter)}
                cy={y(p.engagement)}
                r={p.chapter === curve.stop_chapter ? 6 : 3}
                className={p.chapter === curve.stop_chapter ? 'stop' : undefined}
              >
                <title>
                  {t('betaReaders.report.pointTip', {
                    name: curve.name,
                    chapter: p.chapter,
                    engagement: p.engagement,
                    decision: t(`betaReaders.continue.${p.would_continue}`),
                  })}
                </title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
      <figcaption className="legend">
        {curves.map((curve, i) => (
          <span key={curve.persona_id} className={`key series-${i % 5}`}>
            {curve.name}
            {curve.stop_chapter != null && ` (${t('betaReaders.report.stopsAt', { chapter: curve.stop_chapter })})`}
          </span>
        ))}
      </figcaption>
    </figure>
  )
}
