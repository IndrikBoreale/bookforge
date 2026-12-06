import { useState, type FormEvent } from 'react'
import { useAction } from './useApi'

export type CrudListOptions<Item, Draft, Payload> = {
  create: (payload: Payload) => Promise<unknown>
  update: (id: number, changes: Partial<Payload>) => Promise<unknown>
  remove: (id: number) => Promise<unknown>
  /** Empty form for "add", and the form of an existing item for "edit". */
  emptyDraft: () => Draft
  toDraft: (item: Item) => Draft
  toPayload: (draft: Draft) => Payload
  /** Reloads the list after every successful change. */
  reload: () => unknown
}

/**
 * State of a list whose items are added below and edited inline (outline threads, setups):
 * the add form, the item being edited and the create/update/delete calls, all through one
 * `useAction` (shared `error`). Render it with <EditableList>.
 */
export function useCrudList<Item extends { id: number }, Draft, Payload>(options: CrudListOptions<Item, Draft, Payload>) {
  const { create, update, remove, emptyDraft, toDraft, toPayload, reload } = options
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [editing, setEditing] = useState<{ id: number; draft: Draft } | null>(null)
  const { run, error } = useAction({ reload })

  return {
    draft,
    editing,
    error,
    run,
    changeDraft: (patch: Partial<Draft>) => setDraft({ ...draft, ...patch }),
    changeEditing: (patch: Partial<Draft>) => editing && setEditing({ ...editing, draft: { ...editing.draft, ...patch } }),
    startEdit: (item: Item) => setEditing({ id: item.id, draft: toDraft(item) }),
    cancelEdit: () => setEditing(null),
    add: async (e: FormEvent) => {
      e.preventDefault()
      if (await run(() => create(toPayload(draft)))) setDraft(emptyDraft())
    },
    saveEdit: async (e: FormEvent) => {
      e.preventDefault()
      if (!editing) return
      if (await run(() => update(editing.id, toPayload(editing.draft)))) setEditing(null)
    },
    /** Saves single fields right away, e.g. a status select or "confirm". */
    patch: (item: Item, changes: Partial<Payload>) => void run(() => update(item.id, changes)),
    remove: (item: Item) => void run(() => remove(item.id)),
  }
}

export type CrudList<Item extends { id: number }, Draft, Payload> = ReturnType<typeof useCrudList<Item, Draft, Payload>>
