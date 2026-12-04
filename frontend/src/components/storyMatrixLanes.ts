import type { SetupMark, ThreadLane } from '../outlineApi'

/** One cell of a lane: the line through it and an optional mark on it. */
export type LaneCell = {
  /** Where the line runs in this cell; null = no line */
  line: 'single' | 'start' | 'mid' | 'end' | null
  /** Past the last recorded event: only planned (drawn dashed) */
  planned: boolean
  mark: 'opened' | 'developed' | 'resolved' | 'due' | 'planted' | 'paid' | 'payoff' | null
}

const EMPTY: LaneCell = { line: null, planned: false, mark: null }

function line(n: number, start: number, end: number): LaneCell['line'] {
  if (n < start || n > end) return null
  if (start === end) return 'single'
  return n === start ? 'start' : n === end ? 'end' : 'mid'
}

/**
 * A plot thread from its first event (or planned opening) to its resolution (recorded, else
 * planned, else the last chapter while it is open). Solid up to the last recorded event.
 */
export function threadCell(lane: ThreadLane, n: number, lastChapter: number): LaneCell {
  const chapters = lane.events.map((e) => e.chapter)
  const resolved = lane.events.find((e) => e.kind === 'resolved')?.chapter
  const start = chapters.length ? Math.min(...chapters) : lane.planned_open_chapter
  if (start == null) return n === lane.planned_resolve_chapter ? { ...EMPTY, mark: 'due' } : EMPTY
  const end = resolved ?? Math.max(lane.planned_resolve_chapter ?? 0, ...chapters, lane.status === 'resolved' ? 0 : lastChapter)
  const last = chapters.length ? Math.max(...chapters) : start - 1
  const event = [...lane.events].reverse().find((e) => e.chapter === n)
  const mark = event ? event.kind : !resolved && n === lane.planned_resolve_chapter ? 'due' : null
  return { line: line(n, start, end), planned: n > last, mark }
}

/** A setup from where it was planted to its payoff (made, else planned, else open to the end). */
export function setupCell(setup: SetupMark, n: number, lastChapter: number): LaneCell {
  const start = setup.planted_chapter
  const paid = setup.status === 'paid_off' ? setup.resolved_chapter : null
  const target = paid ?? setup.payoff_chapter
  if (start == null) return n === target ? { ...EMPTY, mark: paid ? 'paid' : 'payoff' } : EMPTY
  const end = target ?? (setup.status === 'planted' ? Math.max(lastChapter, start) : start)
  const mark = n === start ? 'planted' : n === paid ? 'paid' : n === setup.payoff_chapter && !paid ? 'payoff' : null
  return { line: line(n, start, end), planned: !paid && n > start, mark }
}
