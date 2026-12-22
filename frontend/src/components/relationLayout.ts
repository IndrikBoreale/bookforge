import type { Relation, RelationKind } from '../relationsApi'

export const WIDTH = 720
export const HEIGHT = 460
const RADIUS_X = 230
const RADIUS_Y = 180

/** Three groups carry the colour; the exact kind is written out in labels and in the list. */
export type Tone = 'bond' | 'conflict' | 'neutral'
export const TONES = ['bond', 'conflict', 'neutral'] as const satisfies readonly Tone[]

export function toneOf(kind: RelationKind): Tone {
  if (kind === 'rivalry' || kind === 'enmity') return 'conflict'
  return kind === 'work' || kind === 'other' || kind === 'ended' ? 'neutral' : 'bond'
}

const pairKey = (r: Relation) => `${Math.min(r.a_id, r.b_id)}/${Math.max(r.a_id, r.b_id)}`

/** The confirmed relationship of every pair at the end of `chapter`, without ended ones. */
export function relationsAsOf(relations: Relation[], chapter: number): Relation[] {
  const latest = new Map<string, Relation>()
  for (const r of relations) {
    if (r.proposed || r.chapter > chapter) continue
    const known = latest.get(pairKey(r))
    if (!known || known.chapter < r.chapter) latest.set(pairKey(r), r)
  }
  return [...latest.values()].filter((r) => r.kind !== 'ended')
}

/**
 * The characters of all confirmed relationships in ring order: each is followed by one it is
 * connected to where possible, so few lines cross. The order does not depend on the chapter,
 * so nobody moves while stepping through the book.
 */
export function ringOrder(relations: Relation[]): number[] {
  const neighbours = new Map<number, Set<number>>()
  for (const r of relations) {
    if (r.proposed) continue
    for (const [from, to] of [[r.a_id, r.b_id], [r.b_id, r.a_id]]) {
      neighbours.set(from, (neighbours.get(from) ?? new Set()).add(to))
    }
  }
  const degree = (id: number) => neighbours.get(id)?.size ?? 0
  const left = new Set([...neighbours.keys()].sort((a, b) => degree(b) - degree(a) || a - b))
  const order: number[] = []
  while (left.size) {
    const last = order[order.length - 1]
    const next = [...left].find((id) => neighbours.get(last)?.has(id)) ?? [...left][0]
    left.delete(next)
    order.push(next)
  }
  return order
}

export type Point = { x: number; y: number; anchor: 'start' | 'middle' | 'end'; labelX: number; labelY: number }

/** Position of the `i`-th of `count` characters on the ring, with its name outside of it. */
export function ringPoint(i: number, count: number): Point {
  const angle = (2 * Math.PI * i) / count - Math.PI / 2
  const [cos, sin] = [Math.cos(angle), Math.sin(angle)]
  const x = WIDTH / 2 + RADIUS_X * cos
  const y = HEIGHT / 2 + RADIUS_Y * sin
  const anchor = Math.abs(cos) < 0.2 ? 'middle' : cos > 0 ? 'start' : 'end'
  return { x, y, anchor, labelX: x + 14 * cos, labelY: y + 20 * sin + 4 }
}
