import { useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { useLocation } from 'react-router-dom'
import { ApiError } from '../../api'
import { FormRegistryContext, type FormRegistry, type GuardedForm, type UnsavedInput } from '../../useUnsavedInput'
import LeaveGuard from './LeaveGuard'

type Forms = ReadonlyMap<string, GuardedForm>

/** The name of the first field the browser would not accept, e.g. a required one that is empty. */
function checkForm(form: HTMLFormElement | null | undefined) {
  const field = form?.querySelector<HTMLInputElement>('input:invalid, select:invalid, textarea:invalid')
  if (!field) return
  field.checkValidity() // tells a closed section around it, which then opens (`Collapsible`)
  throw new ApiError('leave.invalid', { field: field.labels?.[0]?.firstChild?.textContent ?? field.ariaLabel ?? '' })
}

async function saveForm({ dirty, form, onSave }: UnsavedInput) {
  if (!dirty || !onSave) return
  checkForm(form?.current)
  await onSave()
}

/**
 * The one guard for all forms that register with `useUnsavedInput`, as the router knows only one
 * question at a time.
 */
export default function UnsavedInputGuard({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const [forms, setForms] = useState<Forms>(new Map())
  const [guarded, setGuarded] = useState<string | null>(null)
  const latest = useRef(forms)
  const saveRun = useRef(0)
  const asking = useRef(false)
  useLayoutEffect(() => {
    latest.current = forms
  })

  const registry = useMemo<FormRegistry>(
    () => ({
      report: (id, path, form) => {
        setGuarded(path)
        setForms((all) => new Map(all).set(id, form))
      },
      remove: (id) => setForms((all) => new Map([...all].filter(([key]) => key !== id))),
      // At once, as the caller may reload the page next
      discardAll: () => flushSync(() => latest.current.forEach(({ dirty, input }) => dirty && input.current.onDiscard())),
      unsaved: (match) => [...latest.current.values()].some(({ dirty, input }) => dirty && match(input.current)),
      leaving: () => asking.current,
    }),
    [],
  )

  // One after another: two saves of the same project at a time could overwrite each other. A part
  // that fails does not keep the others from being saved; its input stays, and so does the author.
  // "Stay" meanwhile ends it: what is typed from then on is not meant to be saved. Input that nothing
  // stores goes last, as the question said, and only if the author really leaves.
  async function saveAll() {
    const errors: unknown[] = []
    const run = ++saveRun.current
    for (const { input } of latest.current.values()) {
      if (run !== saveRun.current) break
      await saveForm(input.current).catch((err: unknown) => errors.push(err))
    }
    if (errors.length > 0) throw errors[0]
    if (run === saveRun.current) latest.current.forEach(({ dirty, savable, input }) => dirty && !savable && input.current.onDiscard())
  }

  const unsaved = [...forms.values()].filter((form) => form.dirty)
  const savable = unsaved.filter((form) => form.savable)
  return (
    <FormRegistryContext value={registry}>
      {children}
      {/* By page, not by form: a form that closes once it is saved must not take the question along */}
      {guarded === pathname && (
        <LeaveGuard
          dirty={unsaved.length > 0}
          busy={savable.some((form) => form.busy)}
          onSave={savable.length > 0 ? saveAll : null}
          notStored={savable.length < unsaved.length}
          onDiscard={registry.discardAll}
          onStay={() => void saveRun.current++}
          onAsking={(now) => void (asking.current = now)}
        />
      )}
    </FormRegistryContext>
  )
}
