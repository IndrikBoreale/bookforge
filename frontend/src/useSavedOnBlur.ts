import { useRef } from 'react'
import { useAction } from './useApi'
import { changes, same, useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

const trimmed = <T extends object>(texts: T) =>
  Object.fromEntries(Object.entries(texts).map(([key, text]) => [key, typeof text === 'string' ? text.trim() : text]))

/**
 * Texts without a "save" button, stored when their field loses the focus (`saveOnBlur`), with the
 * app's guard: until a text is stored it counts as unsaved, and a failed save keeps it.
 * `store` sends the unsaved texts, together with another `change` of the card if there is one (a tick
 * box), and updates `saved` before it resolves. Every save takes all unsaved texts along, so none
 * whose save failed is left behind, and a change cannot write an older text over a newer one.
 */
export function useSavedOnBlur<T extends Record<string, string>, Change = never>(
  saved: T,
  store: (texts: Partial<T>, change?: Change) => Promise<unknown>,
) {
  const { values, dirty, edit, discard, stored } = useEdits<T>(saved, trimmed)
  const action = useAction()
  const { attempt, busy } = action
  const last = useRef<Promise<unknown>>(Promise.resolve())
  const sending = useRef<Partial<T> | null>(null)

  // One after another: the second of two quick saves must not be overtaken by the first
  function save(change?: Change) {
    const texts = changes(values, saved)
    sending.current = texts
    const turn = last.current.then(() =>
      attempt(async () => {
        await store(texts, change)
        stored(texts)
      }),
    )
    last.current = turn
      .catch(() => {})
      .then(() => {
        if (sending.current === texts) sending.current = null
      })
    return turn
  }

  useUnsavedInput({ dirty, busy, onSave: () => save(), onDiscard: discard })

  return {
    ...action,
    dirty,
    /** Rejects if it failed; `error` shows it. */
    save,
    /** The value and handlers of the field of `key`. */
    field: (key: keyof T & string) => ({
      value: values[key] ?? '',
      onChange: (e: { target: { value: string } }) => edit({ [key]: e.target.value } as Partial<T>),
      onBlur: () => {
        // The question about leaving moves the focus as well: not the same texts twice
        if (dirty && !same(sending.current, changes(values, saved))) void save().catch(() => {}) // `error` shows it
      },
    }),
  }
}
