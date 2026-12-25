import { useEffect, useRef } from 'react'

/** Both events of one return (visible again, focus) lead to one call. */
const SETTLE_MS = 100
/** Quick changes between two windows: at most one call in this time. */
const PAUSE_MS = 2_000

/**
 * Calls `load` when the author comes back to this tab or window: what it shows may have changed in
 * another one meanwhile. One call at a time; a return during a call or right after it is made up for.
 */
export function useComeBack(load: () => Promise<unknown>) {
  const latest = useRef(load)
  useEffect(() => {
    latest.current = load
  })
  useEffect(() => {
    let timer: number | undefined
    let loading = false
    let again = false
    let gone = false
    let last = 0

    const back = () => {
      if (gone || document.hidden || timer !== undefined) return
      if (loading) again = true
      else timer = window.setTimeout(() => void call(), Math.max(SETTLE_MS, last + PAUSE_MS - Date.now()))
    }
    const call = async () => {
      timer = undefined
      loading = true
      await latest.current().catch(() => undefined) // The next return tries again
      loading = false
      last = Date.now()
      if (!again) return
      again = false
      back()
    }
    document.addEventListener('visibilitychange', back)
    window.addEventListener('focus', back)
    return () => {
      gone = true
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', back)
      window.removeEventListener('focus', back)
    }
  }, [])
}
