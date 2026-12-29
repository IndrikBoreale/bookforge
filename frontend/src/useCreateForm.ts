import { useRef, type FormEvent } from 'react'
import { flushSync } from 'react-dom'
import { useAction } from './useApi'
import { useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

/**
 * A form that creates something and then opens it (`open`), with the question about unsaved input:
 * "Save and leave" creates it as well, but goes where the author wanted to. Spread `form` into the
 * <form>. `comparable` leaves out what is no input worth asking about, e.g. a preset language.
 */
export function useCreateForm<T extends object, R>(
  empty: T,
  create: (values: T) => Promise<R>,
  open: (created: R) => void,
  comparable?: (values: T) => unknown,
) {
  const { values, dirty, edit, discard, stored } = useEdits(empty, comparable)
  const { run, attempt, busy, error } = useAction()
  const ref = useRef<HTMLFormElement>(null)

  async function store() {
    const created = await create(values)
    // At once: opening what was created must not ask about what is stored by now
    flushSync(() => stored(values))
    return created
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form: ref })

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const created = await run(store)
    if (created) open(created)
  }
  return { values, edit, busy, error, form: { ref, onSubmit, inert: busy } }
}
