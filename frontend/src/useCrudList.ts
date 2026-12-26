import { useState, type FormEvent } from 'react'
import { useAction } from './useApi'
import { changes, same } from './useEdits'
import { useOpenForms, type OpenForm } from './useOpenForms'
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
 * - forms at the top for adding and editing (Story Bible): `startNew` opens an empty one
 *   (`id === 'new'`), `startEdit` one with an item; `saveEdit` creates or updates.
 * Any number of `forms` can be open: another "edit" closes only those without a change.
 * `unsavedForm` and `unsavedDraft` are for `useUnsavedInput`, once per form that is shown.
 */
export function useCrudList<Item extends { id: number }, Draft extends object, Payload extends object>(options: CrudListOptions<Item, Draft, Payload>) {
  const { create, update, remove, emptyDraft, toDraft, toPayload, reload } = options
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const { forms, open, change, close, stored, changed } = useOpenForms<number | 'new', Draft>()
  const { run, attempt, busy, busyKey, error, clearError } = useAction({ reload })
  // Several can be under way, and `busyKey` ends with the first one
  const [saving, setSaving] = useState<(number | 'new')[]>([])

  async function storeDraft() {
    await attempt(() => create(toPayload(draft)))
    // Typed meanwhile: the start of the next one
    setDraft((now) => ({ ...emptyDraft(), ...changes(now, draft) }))
  }

  async function storeForm(form: OpenForm<number | 'new', Draft>) {
    const { id, draft: edited, start } = form
    // Only what was changed: the rest may be newer by now, e.g. chapter numbers after a move
    setSaving((all) => [...all, id])
    try {
      await attempt(() => (id === 'new' ? create(toPayload(edited)) : update(id, changes(toPayload(edited), toPayload(start)))))
    } finally {
      setSaving((all) => all.filter((other) => other !== id))
    }
    stored(form, id === 'new')
  }

  const unsavedDraft: UnsavedInput = {
    dirty: !same(draft, emptyDraft()),
    busy,
    onSave: storeDraft,
    onDiscard: () => setDraft(emptyDraft()),
  }

  return {
    draft,
    forms,
    error,
    run,
    busyKey,
    unsavedDraft,
    unsavedForm: (form: OpenForm<number | 'new', Draft>): UnsavedInput => ({
      dirty: changed(form),
      busy,
      onSave: () => storeForm(form),
      onDiscard: () => close(form.id),
    }),
    changeDraft: (patch: Partial<Draft>) => setDraft({ ...draft, ...patch }),
    changeForm: change,
    startNew: (initial?: Partial<Draft>) => {
      clearError()
      open('new', { ...emptyDraft(), ...initial })
    },
    startEdit: (item: Item) => {
      clearError()
      open(item.id, toDraft(item))
    },
    cancelEdit: (id: number | 'new') => {
      clearError()
      close(id)
    },
    add: async (e: FormEvent) => {
      e.preventDefault()
      await storeDraft().catch(() => {}) // `error` shows it
    },
    saveEdit: async (e: FormEvent, form: OpenForm<number | 'new', Draft>) => {
      e.preventDefault()
      await storeForm(form).catch(() => {})
    },
    isSaving: (id: number | 'new') => saving.includes(id),
    /** Saves single fields right away, e.g. a status select or "confirm". */
    patch: (item: Item, changes: Partial<Payload>) => void run(() => update(item.id, changes)),
    /** Deletes the item; closes its form if it was open. */
    remove: async (item: Item) => {
      if (await run(() => remove(item.id).then(() => true))) close(item.id)
    },
  }
}

/** One of `items` is open with unsaved input: ask before new proposals replace them. Leave out
 * proposals that surely stay. */
export const editsProposal = (
  items: { id: number; proposed?: boolean }[],
  { forms }: { forms: OpenForm<number | 'new', object>[] },
) => items.some((item) => item.proposed && forms.some((form) => form.id === item.id && !same(form.draft, form.start)))

export type CrudList<Item extends { id: number }, Draft extends object, Payload extends object> = ReturnType<typeof useCrudList<Item, Draft, Payload>>
