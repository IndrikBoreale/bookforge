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
 * State of an editable list, all through one `useAction` (shared `error`):
 * - edited inline with an add form below (outline threads, setups): `draft`, `add` and
 *   `startEdit`; render it with <EditableList>.
 * - one form at the top for adding and editing (Story Bible): `startNew` opens it empty
 *   (`editing.id === 'new'`), `startEdit` with an item; `saveEdit` creates or updates.
 */
export function useCrudList<Item extends { id: number }, Draft, Payload>(options: CrudListOptions<Item, Draft, Payload>) {
  const { create, update, remove, emptyDraft, toDraft, toPayload, reload } = options
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [editing, setEditing] = useState<{ id: number | 'new'; draft: Draft } | null>(null)
  const { run, busyKey, error, clearError } = useAction({ reload })

  return {
    draft,
    editing,
    error,
    run,
    busyKey,
    changeDraft: (patch: Partial<Draft>) => setDraft({ ...draft, ...patch }),
    changeEditing: (patch: Partial<Draft>) => editing && setEditing({ ...editing, draft: { ...editing.draft, ...patch } }),
    startNew: (initial?: Partial<Draft>) => {
      clearError()
      setEditing({ id: 'new', draft: { ...emptyDraft(), ...initial } })
    },
    startEdit: (item: Item) => {
      clearError()
      setEditing({ id: item.id, draft: toDraft(item) })
    },
    cancelEdit: () => {
      clearError()
      setEditing(null)
    },
    add: async (e: FormEvent) => {
      e.preventDefault()
      if (await run(() => create(toPayload(draft)).then(() => true))) setDraft(emptyDraft())
    },
    saveEdit: async (e: FormEvent) => {
      e.preventDefault()
      if (!editing) return
      const { id, draft: edited } = editing
      const save = () => (id === 'new' ? create(toPayload(edited)) : update(id, toPayload(edited)))
      if (await run(() => save().then(() => true))) setEditing(null)
    },
    /** Saves single fields right away, e.g. a status select or "confirm". */
    patch: (item: Item, changes: Partial<Payload>) => void run(() => update(item.id, changes)),
    /** Deletes the item; closes the form if it was open for this item. */
    remove: async (item: Item) => {
      if (await run(() => remove(item.id).then(() => true)))
        setEditing((current) => (current?.id === item.id ? null : current))
    },
  }
}

export type CrudList<Item extends { id: number }, Draft, Payload> = ReturnType<typeof useCrudList<Item, Draft, Payload>>
