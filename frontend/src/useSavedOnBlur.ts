import { useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useAction } from './useApi'
import { same, useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

type Options<T, Change, Data> = {
  /** What is stored, i.e. the latest answer of the backend; null while it loads. */
  data: Data | null
  /** The texts in it. */
  textsOf: (data: Data | null) => T
  /** Sends one text, or a `change` of the card beside the texts (a tick). What else it needs it reads
   * from `data`, which is up to date even if the page was left meanwhile. */
  store: (data: Data | null, texts: Partial<T>, change?: Change) => Promise<Data>
  onStored: (data: Data) => void
}

const differs = (a = '', b = '') => a.trim() !== b.trim()

/**
 * Texts without a "save" button, stored when their field loses the focus, with the app's guard:
 * until a text is stored it counts as unsaved, and a failed save keeps it.
 * Requests run one after another, each with a single text or change: it is sent as things are when
 * its turn comes, so it cannot bring back what an earlier one replaced, a discarded text is not sent
 * any more, and a refused text holds back no other. Every save tries the texts again that failed.
 */
export function useSavedOnBlur<T extends Record<string, string>, Data, Change = never>(options: Options<T, Change, Data>) {
  const saved = options.textsOf(options.data)
  const { values, edit, discard, stored } = useEdits<T>(saved)
  const action = useAction<'save' | 'replace'>()
  const { attempt, busy, busyKey, error } = action
  const [sending, setSending] = useState<Partial<T>>({})
  const last = useRef<Promise<unknown>>(Promise.resolve())
  const waiting = useRef<Partial<T> | null>(null)
  const turns = useRef(0)
  const changeError = useRef<unknown>(null)
  const latest = useRef({ ...options, values })
  useLayoutEffect(() => {
    latest.current = { ...options, values }
  })

  // Also a text put back to the stored one while another is on its way; not one whose field is gone,
  // as its entry was deleted
  const isUnsaved = (key: string) =>
    (options.data === null || key in saved) &&
    (differs(values[key], saved[key]) || (sending[key] !== undefined && differs(values[key], sending[key])))
  const unsaved = Object.fromEntries(Object.entries(values).filter(([key]) => isUnsaved(key))) as Partial<T>
  const dirty = Object.keys(unsaved).length > 0

  /** Shows an answer at once, as the next request reads `latest`. */
  function show(data: Data, replaced: Partial<T> = {}) {
    // Nothing is rendered any more once the page was left, but requests may still wait: they need the
    // answer and what was typed since, not a text that this one settled
    const { values: typed, textsOf, data: before } = latest.current
    const old = textsOf(before)
    const open = Object.entries(typed).filter(([key, text]) => text !== old[key] && text !== replaced[key])
    latest.current = { ...latest.current, data, values: { ...textsOf(data), ...Object.fromEntries(open) } }
    flushSync(() => {
      latest.current.onStored(data)
      stored(replaced)
    })
  }

  /** `replaced`: texts that are settled with this request, unless they were changed since. */
  async function send(texts: Partial<T>, change?: Change, replaced: Partial<T> = texts) {
    setSending(texts)
    try {
      show(await latest.current.store(latest.current.data, texts, change), replaced)
    } finally {
      setSending({})
    }
  }

  /** One request per text that is still the one to be stored; rejects with the first error. */
  async function sendTexts(texts: Partial<T>, errors: unknown[] = []) {
    for (const [key, text] of Object.entries(texts)) {
      const now = latest.current
      if (now.values[key] !== text) continue
      const part = { [key]: text } as Partial<T>
      if (differs(text, now.textsOf(now.data)[key])) await send(part).catch((err: unknown) => errors.push(err))
      else stored(part) // put back to what is stored
    }
    if (errors.length > 0) throw errors[0]
  }

  function enqueue(texts: Partial<T>, turn: () => Promise<unknown>, key: 'save' | 'replace') {
    waiting.current = texts
    if (turns.current++ === 0) changeError.current = null
    const done = last.current.then(() => attempt(turn, key))
    last.current = done
      .catch(() => {})
      .then(() => {
        turns.current--
        if (waiting.current === texts) waiting.current = null
      })
    return done
  }

  /** Stores the unsaved texts, after a `change` if there is one, which drops the texts of `without`. */
  function save(change?: Change, ...without: (keyof T & string)[]) {
    const texts = { ...unsaved }
    const replaced: Partial<T> = {}
    for (const key of without) {
      replaced[key] = values[key]
      delete texts[key]
    }
    return enqueue(
      texts,
      async () => {
        const errors: unknown[] = []
        if (change !== undefined) await send({}, change, replaced).catch((err: unknown) => void (changeError.current ??= err))
        // A failed text is tried again and keeps its error; a failed change is reported until all is done
        if (changeError.current) errors.push(changeError.current)
        await sendTexts(texts, errors)
      },
      'save',
    )
  }

  function discardAll() {
    discard()
    setSending({}) // what is on its way is none of the author's concern any more
  }

  useUnsavedInput({ dirty, busy, onSave: () => save(), onDiscard: discardAll })

  return {
    dirty,
    busy,
    error,
    /** Rejects if something failed; `error` shows it. */
    save,
    /** For a request that replaces the texts: stores them first, and is not sent if that fails. */
    replace: (request: () => Promise<Data>) =>
      void enqueue(
        unsaved,
        async () => {
          await sendTexts(unsaved)
          show(await request())
        },
        'replace',
      ).catch(() => {}),
    /** `replace` runs: the fields must not take any input. */
    replacing: busyKey === 'replace',
    /** The value and handlers of the field of `key`. */
    field: (key: keyof T & string) => ({
      value: values[key] ?? '',
      onChange: (e: { target: { value: string } }) => edit({ [key]: e.target.value } as Partial<T>),
      onBlur: () => {
        // Only spaces around it: no text of its own
        if (!isUnsaved(key)) discard(key)
        // The question about leaving moves the focus as well: not the same texts twice
        if (dirty && !same(waiting.current, unsaved)) void save().catch(() => {}) // `error` shows it
      },
    }),
  }
}
