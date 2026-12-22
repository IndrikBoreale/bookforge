import { useTranslation } from 'react-i18next'
import type { Relation, RelationOverview } from '../relationsApi'
import { HEIGHT, relationsAsOf, ringOrder, ringPoint, TONES, toneOf, WIDTH } from './relationLayout'

type Props = {
  data: RelationOverview
  chapter: number
  /** Selected character: only their relationships stand out, with labels */
  focus: number | null
  onFocus: (id: number | null) => void
}

/** The characters on a ring and their relationships at the end of a chapter. */
export default function RelationGraph({ data, chapter, focus, onFocus }: Props) {
  const { t } = useTranslation()
  const names = new Map(data.characters.map((c) => [c.id, c.name]))
  const order = ringOrder(data.relations)
  const points = new Map(order.map((id, i) => [id, ringPoint(i, order.length)]))
  const current = relationsAsOf(data.relations, chapter)
  const active = new Set(
    current.filter((r) => focus === null || r.a_id === focus || r.b_id === focus).flatMap((r) => [r.a_id, r.b_id]),
  )
  const describe = (r: Relation) =>
    `${names.get(r.a_id)} – ${names.get(r.b_id)}: ${t(`relations.kind.${r.kind}`)}${r.label ? ` (${r.label})` : ''}`

  return (
    <div className="relation-graph">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={t('relations.graphLabel', { n: chapter })}>
        {current.map((r) => {
          const [a, b] = [points.get(r.a_id), points.get(r.b_id)]
          if (!a || !b) return null
          const faded = focus !== null && r.a_id !== focus && r.b_id !== focus
          return (
            <g key={r.id} className={`edge ${toneOf(r.kind)}${faded ? ' faded' : ''}`}>
              <title>{describe(r)}</title>
              <line className="hit" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
            </g>
          )
        })}
        {order.map((id) => {
          const point = points.get(id)!
          return (
            <g
              key={id}
              className={`node${active.has(id) ? '' : ' faded'}${focus === id ? ' selected' : ''}`}
              role="button"
              tabIndex={0}
              aria-pressed={focus === id}
              aria-label={names.get(id)}
              onClick={() => onFocus(focus === id ? null : id)}
              onKeyDown={(e) => {
                if (e.key !== 'Enter' && e.key !== ' ') return
                e.preventDefault()
                onFocus(focus === id ? null : id)
              }}
            >
              <circle className="hit" cx={point.x} cy={point.y} r={18} />
              <circle cx={point.x} cy={point.y} r={8} />
              <text x={point.labelX} y={point.labelY} textAnchor={point.anchor}>
                {names.get(id)}
              </text>
            </g>
          )
        })}
        {/* Labels only for one character: their lines fan out, so the labels do not collide */}
        {focus !== null &&
          current.map((r) => {
            const other = r.a_id === focus ? r.b_id : r.b_id === focus ? r.a_id : null
            const [from, to] = [points.get(focus), other === null ? undefined : points.get(other)]
            if (!from || !to) return null
            return (
              <text
                key={r.id}
                className="edge-label"
                x={from.x + (to.x - from.x) * 0.62}
                y={from.y + (to.y - from.y) * 0.62}
                textAnchor="middle"
              >
                {t(`relations.kind.${r.kind}`)}
              </text>
            )
          })}
      </svg>
      <ul className="relation-legend">
        {TONES.map((tone) => (
          <li key={tone}>
            <span className={`swatch ${tone}`} /> {t(`relations.tone.${tone}`)}
          </li>
        ))}
      </ul>
    </div>
  )
}
