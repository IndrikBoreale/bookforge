import { useRef, type FormEvent } from 'react'
import { useAction } from './useApi'
import { useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

/**
 * A form that is open only while something is edited and closes once it is saved: `useEdits`, the
 * save and the question about unsaved input in one. `save` stores the values, closes the form and
 * rejects on failure. Spread `form` into the <form>: it takes no input while it is being saved,
 * because what is typed then would go with the form. `busy`: another request runs that writes the
 * same value, so nothing can be saved until it is done. `scope`: see `useUnsavedInput`.
 * Everything that stays on the page after a save uses `useEdits` and `useUnsavedInput` itself.
 */
export function useEditForm<T extends object>(
  saved: T,
  save: (values: T) => Promise<unknown>,
  options: { comparable?: (values: T) => unknown; busy?: boolean; scope?: string } = {},
) {
  const { values, dirty, edit, discard, stored } = useEdits(saved, options.comparable)
  const { run, attempt, busy: saving, error, clearError } = useAction()
  const busy = saving || !!options.busy
  const ref = useRef<HTMLFormElement>(null)

  async function store() {
    await save(values)
    stored(values)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form: ref, scope: options.scope })

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void run(store)
  }
  /** Closed without saving. */
  const cancel = () => {
    discard()
    clearError()
  }
  return { values, edit, cancel, busy, error, form: { ref, onSubmit, inert: saving } }
}
