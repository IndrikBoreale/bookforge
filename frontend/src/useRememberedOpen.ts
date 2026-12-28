import { useState } from 'react'

const KEY = 'bookforge.panel.'

/** Whether the author left the section `id` open; `fallback` until they have opened or closed it once. */
export function readOpen(id: string, fallback: boolean) {
  try {
    const v = localStorage.getItem(KEY + id)
    return v === null ? fallback : v === '1'
  } catch {
    return fallback
  }
}

export function storeOpen(id: string, open: boolean) {
  try {
    localStorage.setItem(KEY + id, open ? '1' : '0')
  } catch {
    // localStorage not available
  }
}

/** A reason to open: something that holds, the name of what is asked for, or how much is waiting. */
export type Reason = boolean | string | number | null

/**
 * A closed section that remembers whether the author left it open. It also opens by itself when a
 * reason arises (one that holds from now on, a new name, a higher number), which is not remembered.
 * `fallback` says whether it is open until the author has opened or closed it once.
 * Only the author closes it (`toggle`), and it then stays closed until there is a new reason.
 */
export function useRememberedOpen(id: string, reasons: Reason[], fallback = false) {
  const [open, setOpen] = useState(() => readOpen(id, fallback) || reasons.some(Boolean))
  const [seen, setSeen] = useState(reasons)
  if (reasons.some((reason, i) => reason !== seen[i])) {
    setSeen(reasons)
    if (reasons.some((reason, i) => reason && reason !== seen[i] && !(Number(reason) < Number(seen[i])))) setOpen(true)
  }
  const toggle = (next: boolean) => {
    setOpen(next)
    storeOpen(id, next)
  }
  return [open, toggle] as const
}
