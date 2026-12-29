import { useEffect, useRef, type FormEvent } from 'react'
import { flushSync } from 'react-dom'
import { useAction } from './useApi'
import { useEdits } from './useEdits'
import { useLeaving, useUnsavedInput } from './useUnsavedInput'

/**
 * A form that creates something and then opens it (`open`), with the question about unsaved input:
 * "Save and leave" creates it as well, but goes where the author wanted to. Spread `form` into the
 * <form>. `reload`: shows what was created on this page, in case the author stays here after all.
 * `comparable` leaves out what is no input worth asking about, e.g. a preset language.
 */
export function useCreateForm<T extends object, R>(
  empty: T,
  create: (values: T) => Promise<R>,
  open: (created: R) => void,
  options: { reload?: () => unknown; comparable?: (values: T) => unknown } = {},
) {
  const { values, dirty, edit, discard, stored } = useEdits(empty, options.comparable)
  const { run, attempt, busy, error } = useAction()
  const leaving = useLeaving()
  const ref = useRef<HTMLFormElement>(null)
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => void (mounted.current = false)
  }, [])

  async function store() {
    const created = await create(values)
    // Asked before the input is stored: the question then ends by itself
    const stays = mounted.current && !leaving()
    // At once: opening what was created must not ask about what is stored by now
    flushSync(() => stored(values))
    return { created, stays }
  }

  /** Not a part of the save: if it fails, there is nothing to create again. */
  const show = () => void options.reload?.()

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store).then(show), onDiscard: discard, form: ref })

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const { pathname } = window.location
    const done = await run(store)
    if (!done) return
    // The author may have gone somewhere else meanwhile
    if (done.stays && window.location.pathname === pathname) open(done.created)
    else show()
  }
  return { values, edit, busy, error, form: { ref, onSubmit, inert: busy } }
}
