import { useCallback, useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'

/** What the router keeps in each history entry. */
type Entry = { key?: string; idx?: number } | null
const entry = () => history.state as Entry

/**
 * Puts the history back to the page on the screen after a blocked step was answered with "stay".
 * The router takes back one step on its own. Of two quick steps back it takes the second one for its
 * own, so the address stays that of another page. `stepBlocked` tells that the router starts to take
 * a step back; `returnHere` repairs what is left, at once or as soon as the router is done.
 */
export function useReturnHere() {
  const { key } = useLocation()
  const here = useRef<number | null>(null)
  const undoing = useRef(false)
  const wanted = useRef(false)

  useEffect(() => {
    // The first page of a visit has no key in its entry
    here.current = (entry()?.key ?? 'default') === key ? (entry()?.idx ?? null) : null
  }, [key])

  const returnHere = useCallback(() => {
    wanted.current = undoing.current
    const now = entry()?.idx
    if (undoing.current || here.current === null || now === undefined || now === here.current) return
    history.go(here.current - now)
  }, [])

  useEffect(() => {
    // Before the router hears of the step (it may block this one as well) and after it
    const before = () => void (undoing.current = false)
    const after = () => wanted.current && returnHere()
    window.addEventListener('popstate', before, { capture: true })
    window.addEventListener('popstate', after)
    return () => {
      window.removeEventListener('popstate', before, { capture: true })
      window.removeEventListener('popstate', after)
    }
  }, [returnHere])

  const stepBlocked = useCallback(() => void (undoing.current = true), [])
  return { stepBlocked, returnHere }
}
