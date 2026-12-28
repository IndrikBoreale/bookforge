import { useState } from 'react'
import type { ReviewDecision, ReviewEntry } from './bookImportApi'
import { aliasesToText, textToAliases, type EntityDraft } from './entityDraft'
import { same } from './useEdits'

export type ReviewDraft = Omit<EntityDraft, 'type'>

const saved = (entry: ReviewEntry): ReviewDraft => ({
  name: entry.name,
  aliasText: aliasesToText(entry.aliases),
  description: entry.description,
})

/** What differs from the proposal, as the backend takes it. */
function edits(entry: ReviewEntry, draft: ReviewDraft) {
  const before = saved(entry)
  return {
    ...(draft.name.trim() !== before.name && { name: draft.name.trim() }),
    ...(!same(textToAliases(draft.aliasText), textToAliases(before.aliasText)) && { aliases: textToAliases(draft.aliasText) }),
    ...(draft.description !== before.description && { description: draft.description }),
  }
}

/**
 * The author's decisions on the review page of an import: every entry is accepted as proposed unless
 * it was deselected or edited. They belong to the entry's ID, so proposals that arrive or go while the
 * page is open leave the others alone.
 */
export function useImportReview(entries: ReviewEntry[]) {
  const [rejected, setRejected] = useState<ReadonlySet<number>>(new Set())
  const [drafts, setDrafts] = useState<Record<number, Partial<ReviewDraft>>>({})

  const draft = (entry: ReviewEntry): ReviewDraft => ({ ...saved(entry), ...drafts[entry.id] })
  const changed = (entry: ReviewEntry) => Object.keys(edits(entry, draft(entry))).length > 0
  const isSelected = (entry: ReviewEntry) => !rejected.has(entry.id)
  const selected = entries.filter(isSelected)

  return {
    draft,
    changed,
    isSelected,
    selected: selected.length,
    rejected: entries.length - selected.length,
    dirty: entries.some((entry) => !isSelected(entry) || changed(entry)),
    select: (some: ReviewEntry[], on: boolean) =>
      setRejected((before) => {
        const next = new Set(before)
        for (const { id } of some) {
          if (on) next.delete(id)
          else next.add(id)
        }
        return next
      }),
    edit: (entry: ReviewEntry, patch: Partial<ReviewDraft>) =>
      setDrafts((all) => ({ ...all, [entry.id]: { ...all[entry.id], ...patch } })),
    undo: (entry: ReviewEntry) => setDrafts((all) => ({ ...all, [entry.id]: {} })),
    discard: () => {
      setRejected(new Set())
      setDrafts({})
    },
    decision: (): ReviewDecision => ({
      accept: selected.map((entry) => ({ id: entry.id, ...edits(entry, draft(entry)) })),
      reject: entries.filter((entry) => !isSelected(entry)).map(({ id }) => id),
    }),
  }
}
