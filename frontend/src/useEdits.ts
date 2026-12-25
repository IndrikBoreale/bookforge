import { useState } from 'react'

/** The same values, whatever the objects behind them. */
export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

/** The fields of `now` that differ from `before`. */
export const changes = <T extends object>(now: T, before: Partial<T>) =>
  Object.fromEntries(Object.entries(now).filter(([key, value]) => !same(value, before[key as keyof T]))) as Partial<T>

/**
 * The input of a form with a "save" button. Only what the author changed is kept here; every other
 * field shows `saved`, also after it was loaded anew. `dirty` compares with `saved`: false again
 * once the text is back to what it was. `comparable` leaves out differences that mean nothing, e.g.
 * empty lines in a list.
 * Saving: `const sent = form.values`, store them, update `saved`, then `form.stored(sent)`, which
 * keeps what was typed meanwhile.
 */
export function useEdits<T extends object>(saved: T, comparable: (values: T) => unknown = (values) => values) {
  const [edits, setEdits] = useState<Partial<T>>({})
  const values: T = { ...saved, ...edits }
  return {
    values,
    dirty: Object.keys(edits).length > 0 && !same(comparable(values), comparable(saved)),
    edit: (patch: Partial<T>) => setEdits((e) => ({ ...e, ...patch })),
    /** Back to the saved values: all fields, or only the given ones. */
    discard: (...keys: (keyof T)[]) =>
      setEdits((e) => {
        const rest = { ...e }
        for (const key of keys) delete rest[key]
        return keys.length > 0 ? rest : {}
      }),
    stored: (sent: Partial<T>) => setEdits((e) => changes(e, sent) as Partial<T>),
  }
}
