import { useState } from 'react'
import type { ImportReview, ReviewDecision, ReviewEntry } from './bookImportApi'
import { aliasesToText, textToAliases, type EntityDraft } from './entityDraft'
import { same } from './useEdits'

export type ReviewDraft = Omit<EntityDraft, 'type'>

/** One line of the page: a proposal, several that become one, or a change to an entry of the series. */
export type ReviewRow = ReviewEntry & {
  /** The description of an entry of the series until now; its ID is negative */
  before?: string
  /** The merged entry this proposal was taken out of */
  apartFrom?: number
}

const saved = (row: ReviewRow): ReviewDraft => ({
  name: row.name,
  aliasText: aliasesToText(row.aliases),
  description: row.description,
})

/** What differs from the proposal, as the backend takes it. */
function edits(row: ReviewRow, draft: ReviewDraft) {
  const before = saved(row)
  return {
    ...(draft.name.trim() !== before.name && { name: draft.name.trim() }),
    ...(!same(textToAliases(draft.aliasText), textToAliases(before.aliasText)) && { aliases: textToAliases(draft.aliasText) }),
    ...(draft.description !== before.description && { description: draft.description }),
  }
}

/** The proposals a row stands for. */
const ids = (row: ReviewRow) => (row.merged_from.length > 0 ? row.merged_from.map(({ id }) => id) : [row.id])

function without<T>(all: Record<number, T>, some: number[]): Record<number, T> {
  return Object.fromEntries(Object.entries(all).filter(([id]) => !some.includes(Number(id))))
}

/**
 * The author's decisions on the review page of an import: every entry is accepted as proposed unless
 * it was deselected or edited; what is probably minor is deselected at first. They belong to the
 * entry's ID, so proposals that arrive or go while the page is open leave the others alone.
 */
export function useImportReview(review: ImportReview | null | undefined) {
  const [choices, setChoices] = useState<Record<number, boolean>>({})
  const [drafts, setDrafts] = useState<Record<number, Partial<ReviewDraft>>>({})
  const [apart, setApart] = useState<ReadonlySet<number>>(new Set())

  // Decided about on its own: if it is merged later, the decision is not about the whole entry
  const [alone, setAlone] = useState<ReadonlySet<number>>(new Set())
  const isApart = ({ id: first, merged_from }: ReviewEntry) => merged_from.length > 0 && (apart.has(first) || merged_from.some(({ id }) => alone.has(id)))
  /** Rows that are apart stay so until the author merges them again. */
  const decide = (some: ReviewRow[], decided: (row: ReviewRow) => boolean) =>
    setAlone((all) => {
      const next = new Set(all)
      for (const row of some.filter(({ merged_from, apartFrom }) => merged_from.length === 0 && apartFrom === undefined)) {
        if (decided(row)) next.add(row.id)
        else next.delete(row.id)
      }
      return next
    })

  const rows: ReviewRow[] = [
    ...(review?.entries ?? []).flatMap((entry): ReviewRow[] =>
      isApart(entry)
        ? entry.merged_from.map((source) => ({ ...source, analysed: false, minor: entry.minor, merged_from: [], apartFrom: entry.id }))
        : [entry],
    ),
    ...(review?.series_changes ?? []).map((change): ReviewRow => ({
      ...change,
      aliases: [],
      first_chapter: null,
      analysed: false,
      minor: false,
      merged_from: [],
    })),
  ]

  const draft = (row: ReviewRow): ReviewDraft => ({ ...saved(row), ...drafts[row.id] })
  const changed = (row: ReviewRow) => Object.keys(edits(row, draft(row))).length > 0
  const isSelected = (row: ReviewRow) => choices[row.id] ?? !row.minor
  const selected = rows.filter(isSelected)
  const rejected = rows.filter((row) => !isSelected(row))

  return {
    rows,
    draft,
    changed,
    isSelected,
    selected: selected.length,
    rejected: rejected.length,
    dirty: rows.some((row) => isSelected(row) === row.minor || changed(row) || row.apartFrom !== undefined),
    // Only what differs is a decision: "All" must not keep entries apart that are merged later
    select: (some: ReviewRow[], on: boolean) => {
      decide(some, (row) => on === row.minor || changed(row))
      setChoices((all) => ({
        ...without(all, some.map(({ id }) => id)),
        ...Object.fromEntries(some.filter(({ minor }) => on === minor).map(({ id }) => [id, on])),
      }))
    },
    edit: (row: ReviewRow, patch: Partial<ReviewDraft>) => {
      decide([row], () => true)
      setDrafts((all) => ({ ...all, [row.id]: { ...all[row.id], ...patch } }))
    },
    undo: (row: ReviewRow) => {
      decide([row], () => row.id in choices)
      setDrafts((all) => without(all, [row.id]))
    },
    /** Leaves the proposals of a merged entry as they are, all selected or deselected as it was. */
    separate: (row: ReviewRow) => {
      setApart((all) => new Set(all).add(row.id))
      setDrafts((all) => without(all, ids(row)))
      setChoices((all) => ({ ...all, ...Object.fromEntries(ids(row).map((id) => [id, isSelected(row)])) }))
    },
    /** Merges them again, as Claude suggested. */
    join: (first: number) => {
      const sources = review?.entries.find(({ id }) => id === first)?.merged_from.map(({ id }) => id) ?? []
      setApart((all) => new Set([...all].filter((id) => id !== first)))
      setAlone((all) => new Set([...all].filter((id) => !sources.includes(id))))
      setDrafts((all) => without(all, sources))
      setChoices((all) => without(all, sources))
    },
    discard: () => {
      setChoices({})
      setDrafts({})
      setApart(new Set())
      setAlone(new Set())
    },
    decision: (): ReviewDecision => ({
      read_at: review?.read_at,
      analysed_at: review?.analysed_at,
      accept: selected.filter(({ id }) => id > 0).map((row) => ({ id: row.id, ...(row.analysed && { sources: ids(row) }), ...edits(row, draft(row)) })),
      reject: rejected.filter(({ id }) => id > 0).flatMap(ids),
      accept_series: selected.filter(({ id }) => id < 0).map((row) => ({ id: row.id, ...edits(row, draft(row)) })),
      reject_series: rejected.filter(({ id }) => id < 0).map(({ id }) => id),
    }),
    /** Names of everything decided here, for the answer. */
    names: () => new Map([...rows.flatMap((row) => row.merged_from.map((source) => [source.id, source.name] as const)), ...rows.map((row) => [row.id, draft(row).name] as const)]),
  }
}
