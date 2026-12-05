import type { LogicIssue } from '../chaptersApi'
import type { CheckReport, Issue } from '../checksApi'

/** A finding located in the editor text (M28). */
export type EditorMark =
  | { source: 'check'; start: number; end: number; issue: Issue }
  | { source: 'logic'; start: number; end: number; issue: LogicIssue }

const WINDOW = 400 // how far a check finding may have moved since the check

/**
 * Where a check finding is now: at its offset, else the occurrence of its text nearest to the
 * old offset, else gone. `taken` holds the starts already claimed by other findings, so several
 * findings of the same short text (e.g. "...") keep their own occurrences after an edit.
 */
function locateCheck(content: string, issue: Issue, taken: Set<number>): number | null {
  const free = (at: number) => !taken.has(at)
  if (free(issue.offset) && content.slice(issue.offset, issue.offset + issue.length) === issue.text) return issue.offset
  if (!issue.text.trim()) return null
  const from = Math.max(0, issue.offset - WINDOW)
  const to = Math.min(content.length, issue.offset + issue.length + WINDOW)
  let best: number | null = null
  for (let at = content.indexOf(issue.text, from); at >= 0 && at + issue.text.length <= to; at = content.indexOf(issue.text, at + 1)) {
    if (free(at) && (best === null || Math.abs(at - issue.offset) < Math.abs(best - issue.offset))) best = at
  }
  return best
}

/** A quote of a whole-book finding: exactly, else by its first words (Claude may shorten it). */
function locateQuote(content: string, quote: string): [number, number] | null {
  const lower = content.toLowerCase()
  const q = quote.trim().toLowerCase()
  if (!q) return null
  let at = lower.indexOf(q)
  if (at >= 0) return [at, at + q.length]
  const head = q.split(/\s+/).slice(0, 4).join(' ')
  at = head.length > 8 ? lower.indexOf(head) : -1
  return at >= 0 ? [at, at + head.length] : null
}

export function editorMarks(content: string, report: CheckReport | null, issues: LogicIssue[], chapter: number): EditorMark[] {
  const marks: EditorMark[] = []
  const taken = new Set<number>()
  for (const issue of report?.issues ?? []) {
    const start = locateCheck(content, issue, taken)
    if (start === null) continue
    taken.add(start)
    marks.push({ source: 'check', start, end: start + issue.length, issue })
  }
  for (const issue of issues) {
    const own = issue.quotes?.find((q) => q.chapter === chapter)?.quote
    const span = locateQuote(content, own || issue.quote)
    if (span) marks.push({ source: 'logic', start: span[0], end: span[1], issue })
  }
  // In text order; overlapping marks keep the earlier one (the backdrop cannot nest them)
  marks.sort((a, b) => a.start - b.start)
  return marks.filter((m, i) => i === 0 || m.start >= marks[i - 1].end)
}

export function markClass(mark: EditorMark) {
  return mark.source === 'logic' ? 'mark-logic' : `mark-${mark.issue.kind}`
}
