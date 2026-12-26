import { useState } from 'react'
import { same } from './useEdits'

export type OpenForm<Id, Draft> = { id: Id; draft: Draft; start: Draft }

const changed = <Id, Draft>({ draft, start }: OpenForm<Id, Draft>) => !same(draft, start)

/**
 * The edit forms of a list. Opening one more never costs input: forms with a change stay open beside
 * it, only those without one close. Each form registers on its own (`useUnsavedInput`).
 */
export function useOpenForms<Id, Draft extends object>() {
  const [forms, setForms] = useState<OpenForm<Id, Draft>[]>([])
  return {
    /** The one opened last comes first. */
    forms,
    changed,
    /** One that is open with a change already comes to the front as it is. */
    open: (id: Id, start: Draft) =>
      setForms((all) => {
        const kept = all.filter(changed)
        const form = kept.find((f) => f.id === id) ?? { id, draft: start, start }
        return [form, ...kept.filter((f) => f !== form)]
      }),
    change: (id: Id, patch: Partial<Draft>) =>
      setForms((all) => all.map((f) => (f.id === id ? { ...f, draft: { ...f.draft, ...patch } } : f))),
    close: (id: Id) => setForms((all) => all.filter((f) => f.id !== id)),
    /** `sent` is saved: closes its form, unless something was typed meanwhile (or `always`). */
    stored: (sent: OpenForm<Id, Draft>, always = false) =>
      setForms((all) =>
        all.flatMap((f) => {
          if (f.id !== sent.id || f.start !== sent.start) return [f] // Another form, opened meanwhile
          return always || f.draft === sent.draft ? [] : [{ ...f, start: sent.draft }]
        }),
      ),
  }
}

/** Which entries of a list are open for editing, if each form keeps its own input: any number at once. */
export function useOpenIds<Id>() {
  const [ids, setIds] = useState<Id[]>([])
  return {
    isOpen: (id: Id) => ids.includes(id),
    open: (id: Id) => setIds((all) => (all.includes(id) ? all : [...all, id])),
    close: (id: Id) => setIds((all) => all.filter((open) => open !== id)),
  }
}
