import { useCallback, useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'

/** What the router keeps in each history entry. */
type Entry = { key?: string; idx?: number } | null
const entry = () => history.state as Entry

/**
 * Tells how far the history is away from the page on the screen after the router blocked a step.
 * The router takes back one step on its own. Of two quick steps it takes the second one for its own,
 * so the address stays that of another page. `stepBlocked` tells that the router starts to take a
 * step back; `whenSettled` calls back with the steps that lead to this page (0: it is there), at
 * once or as soon as the router is done. Only the latest call counts.
 */
export function useHistoryDistance() {
  const { key } = useLocation()
  const here = useRef<number | null>(null)
  const undoing = useRef(false)
  const waiting = useRef<((away: number) => void) | null>(null)

  useEffect(() => {
    // The first page of a visit has no key in its entry
    here.current = (entry()?.key ?? 'default') === key ? (entry()?.idx ?? null) : null
  }, [key])

  const whenSettled = useCallback((then: (away: number) => void) => {
    waiting.current = undoing.current ? then : null
    if (undoing.current) return
    const now = entry()?.idx
    then(here.current === null || now === undefined ? 0 : here.current - now)
  }, [])

  useEffect(() => {
    // Before the router hears of the step (it may block this one as well) and after it
    const before = () => void (undoing.current = false)
    const after = () => waiting.current && whenSettled(waiting.current)
    window.addEventListener('popstate', before, { capture: true })
    window.addEventListener('popstate', after)
    return () => {
      window.removeEventListener('popstate', before, { capture: true })
      window.removeEventListener('popstate', after)
    }
  }, [whenSettled])

  const stepBlocked = useCallback(() => void (undoing.current = true), [])
  return { stepBlocked, whenSettled }
}
