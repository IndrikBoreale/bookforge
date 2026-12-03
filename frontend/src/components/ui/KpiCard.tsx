import type { ReactNode } from 'react'

export interface KpiCardProps {
  label: string
  value: ReactNode
  /** Short trend or context text below the value. */
  trend?: string
  /** Colours the trend text: `ok` green, `bad` red, nothing muted. */
  tone?: 'ok' | 'bad'
  /** Data points of a small line chart in the corner (at least two). */
  spark?: number[]
}

const W = 96
const H = 28

/** Points of an inline SVG polyline, scaled into W×H with a 2 px margin. */
function sparkPoints(values: number[]) {
  const min = Math.min(...values)
  const span = Math.max(...values) - min || 1
  const step = (W - 4) / (values.length - 1)
  return values.map((v, i) => `${(2 + i * step).toFixed(1)},${(H - 2 - ((v - min) / span) * (H - 4)).toFixed(1)}`).join(' ')
}

/** One key figure: label, big value, optional trend text and sparkline. */
export default function KpiCard({ label, value, trend, tone, spark }: KpiCardProps) {
  return (
    <div className="kpi">
      <span className="kpi-label" title={label}>{label}</span>
      <strong className="kpi-value">{value}</strong>
      {trend && <span className={`kpi-trend ${tone ?? ''}`}>{trend}</span>}
      {spark && spark.length > 1 && (
        <svg className="kpi-spark" viewBox={`0 0 ${W} ${H}`} width={W} height={H} aria-hidden>
          <polyline points={sparkPoints(spark)} />
        </svg>
      )}
    </div>
  )
}
