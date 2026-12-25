import { useRef, type FormEvent } from 'react'
import { useAction } from './useApi'
import { useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

/**
 * A form that is open only while something is edited and closes once it is saved: `useEdits`, the
 * save and the question about unsaved input in one. `save` stores the values, closes the form and
 * rejects on failure. Spread `form` into the <form>: it takes no input while it is being saved,
 * because what is typed then would go with the form.
 * Everything that stays on the page after a save uses `useEdits` and `useUnsavedInput` itself.
 */
export function useEditForm<T extends object>(
  saved: T,
  save: (values: T) => Promise<unknown>,
  comparable?: (values: T) => unknown,
) {
  const { values, dirty, edit, discard, stored } = useEdits(saved, comparable)
  const { run, attempt, busy, error, clearError } = useAction()
  const ref = useRef<HTMLFormElement>(null)

  async function store() {
    await save(values)
    stored(values)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form: ref })

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void run(store)
  }
  /** Closed without saving. */
  const cancel = () => {
    discard()
    clearError()
  }
  return { values, edit, cancel, busy, error, form: { ref, onSubmit, inert: busy } }
}
