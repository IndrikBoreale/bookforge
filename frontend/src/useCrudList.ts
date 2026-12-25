import { useState, type FormEvent } from 'react'
import { useAction } from './useApi'
import { changes, same } from './useEdits'
import type { UnsavedInput } from './useUnsavedInput'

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
 * `unsaved` holds the open edit form and the add form for `useUnsavedInput`; <EditableList>
 * registers both on its own.
 */
export function useCrudList<Item extends { id: number }, Draft extends object, Payload extends object>(options: CrudListOptions<Item, Draft, Payload>) {
  const { create, update, remove, emptyDraft, toDraft, toPayload, reload } = options
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [editing, setEditing] = useState<{ id: number | 'new'; draft: Draft; start: Draft } | null>(null)
  const { run, attempt, busy, busyKey, error, clearError } = useAction({ reload })

  function open(id: number | 'new', start: Draft) {
    clearError()
    setEditing({ id, draft: start, start })
  }

  async function storeDraft() {
    await attempt(() => create(toPayload(draft)))
    // Typed meanwhile: the start of the next one
    setDraft((now) => ({ ...emptyDraft(), ...changes(now, draft) }))
  }

  async function storeEditing() {
    if (!editing) return
    const { id, draft: edited, start } = editing
    // Only what was changed: the rest may be newer by now, e.g. chapter numbers after a move
    await attempt(
      () => (id === 'new' ? create(toPayload(edited)) : update(id, changes(toPayload(edited), toPayload(start)))),
      'saveEdit',
    )
    setEditing((now) => {
      if (now?.start !== start) return now // Another form, opened meanwhile
      return now === editing || id === 'new' ? null : { ...now, start: edited }
    })
  }

  const unsaved: Record<'editing' | 'draft', UnsavedInput> = {
    editing: {
      dirty: editing !== null && !same(editing.draft, editing.start),
      busy,
      onSave: storeEditing,
      onDiscard: () => setEditing(null),
    },
    draft: {
      dirty: !same(draft, emptyDraft()),
      busy,
      onSave: storeDraft,
      onDiscard: () => setDraft(emptyDraft()),
    },
  }

  return {
    draft,
    editing,
    error,
    run,
    busyKey,
    unsaved,
    changeDraft: (patch: Partial<Draft>) => setDraft({ ...draft, ...patch }),
    changeEditing: (patch: Partial<Draft>) => editing && setEditing({ ...editing, draft: { ...editing.draft, ...patch } }),
    startNew: (initial?: Partial<Draft>) => open('new', { ...emptyDraft(), ...initial }),
    startEdit: (item: Item) => open(item.id, toDraft(item)),
    cancelEdit: () => {
      clearError()
      setEditing(null)
    },
    add: async (e: FormEvent) => {
      e.preventDefault()
      await storeDraft().catch(() => {}) // `error` shows it
    },
    saveEdit: async (e: FormEvent) => {
      e.preventDefault()
      await storeEditing().catch(() => {})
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

/** One of `items` is open with unsaved input: ask before new proposals replace them. Leave out
 * proposals that surely stay. */
export const editsProposal = (
  items: { id: number; proposed?: boolean }[],
  { editing, unsaved }: Pick<CrudList<{ id: number }, object, object>, 'editing' | 'unsaved'>,
) => unsaved.editing.dirty && items.some((item) => item.proposed && item.id === editing?.id)

export type CrudList<Item extends { id: number }, Draft extends object, Payload extends object> = ReturnType<typeof useCrudList<Item, Draft, Payload>>
