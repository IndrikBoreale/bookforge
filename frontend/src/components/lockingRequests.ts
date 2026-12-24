import { useCallback, useEffect, useRef, useSyncExternalStore } from 'react'
import type { ChapterDetail } from '../chaptersApi'

/** Requests whose chapter keeps no input meanwhile: the approval (text) and the scene plan (plan). */
export type LockingRequest = 'approve' | 'beats'

type Ended = { key: string; result: ChapterDetail | null; error: unknown }

// Outside of React: a view opened again while its chapter's request still runs must know of it.
const running = new Map<string, LockingRequest>()
const listeners = new Set<(ended?: Ended) => void>()

const keyOf = (slug: string, number: number) => `${slug}/${number}`
const notify = (ended?: Ended) => [...listeners].forEach((listener) => listener(ended))

function subscribe(listener: (ended?: Ended) => void) {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

export const isLockingRequest = (label: string): label is LockingRequest => label === 'approve' || label === 'beats'

/** Marks the request as running; the returned function ends it with its result or error. */
export function beginLockingRequest(slug: string, number: number, request: LockingRequest) {
  const key = keyOf(slug, number)
  running.set(key, request)
  notify()
  return (result: ChapterDetail | null, error: unknown) => {
    running.delete(key)
    notify({ key, result, error })
  }
}

/** The locking request that runs for this chapter, whichever view started it; `onEnd` gets its outcome. */
export function useLockingRequest(slug: string, number: number, onEnd: (result: ChapterDetail | null, error: unknown) => void) {
  const key = keyOf(slug, number)
  const latest = useRef(onEnd)
  useEffect(() => {
    latest.current = onEnd
  })
  useEffect(() => subscribe((ended) => ended?.key === key && latest.current(ended.result, ended.error)), [key])
  return useSyncExternalStore(
    subscribe,
    useCallback(() => running.get(key) ?? null, [key]),
  )
}
