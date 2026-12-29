import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, type RefObject } from 'react'
import { useLocation } from 'react-router-dom'

export type UnsavedInput = {
  /** There is input that would be lost (`dirty` of `useEdits`). Must become false once it is saved. */
  dirty: boolean
  /** A request runs that saves or replaces the input: nothing can be saved until it is done. */
  busy?: boolean
  /** Saves the input; rejects if that failed (`attempt` of `useAction`). Left out if nothing stores
   * the input, e.g. an instruction for Claude: the question then says that it is lost. */
  onSave?: () => Promise<unknown>
  /** Puts the saved values back, so `dirty` becomes false. */
  onDiscard: () => void
  /** The form element, if there is one: input the browser finds invalid is not sent. */
  form?: RefObject<HTMLFormElement | null>
  /** The form goes when the chapter moves on (another text or status, Claude writes), as the tools and
   * questions of the chapter view do: it does not load a chapter unasked while there is such input. */
  temporary?: boolean
  /** Names the forms that one action on the page replaces or keeps, so it can ask about them (`useLoss`). */
  scope?: string
}

/** A form as the guard knows it; `input` always holds the latest callbacks. */
export type GuardedForm = { dirty: boolean; busy: boolean; savable: boolean; input: RefObject<UnsavedInput> }

export type FormRegistry = {
  report: (id: string, pathname: string, form: GuardedForm) => void
  remove: (id: string) => void
  discardAll: () => void
  /** Some form with unsaved input matches. */
  unsaved: (match: (input: UnsavedInput) => boolean) => boolean
  /** The author wants to leave the page: is being asked, or the next page still loads. */
  leaving: () => boolean
}

export const FormRegistryContext = createContext<FormRegistry>({ report: () => {}, remove: () => {}, discardAll: () => {}, unsaved: () => false, leaving: () => false })

/**
 * Registers a form with the app's one guard (`components/ui/UnsavedInputGuard.tsx`), which asks
 * before its unsaved input is lost. A page may have any number of them; "save and leave" saves
 * those with input one after another.
 */
export function useUnsavedInput(input: UnsavedInput) {
  const { report, remove } = useContext(FormRegistryContext)
  const { pathname } = useLocation()
  const id = useId()
  const latest = useRef(input)
  const { dirty, busy = false } = input
  const savable = !!input.onSave

  // Before the browser paints: the next click may already leave the page
  useLayoutEffect(() => {
    latest.current = input
  })
  useLayoutEffect(() => report(id, pathname, { dirty, busy, savable, input: latest }), [report, id, pathname, dirty, busy, savable])
  useEffect(() => () => remove(id), [remove, id])
}

/** Drops all unsaved input of the page, for an action that replaces it with the author's consent. */
export const useDiscardUnsavedInput = () => useContext(FormRegistryContext).discardAll

/** Asks whether a form that matches holds unsaved input. */
export const useUnsaved = () => useContext(FormRegistryContext).unsaved

/** Tells whether the author is leaving the page after a question: what ends meanwhile must not open another page. */
export const useLeaving = () => useContext(FormRegistryContext).leaving
