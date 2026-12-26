import { useCallback } from 'react'
import { useLocation } from 'react-router-dom'

/** How long the page may still grow above the element, e.g. while a form there loads */
const SETTLE_MS = 3_000
const TAKES_OVER = ['wheel', 'touchmove', 'pointerdown', 'keydown'] as const

/**
 * Props for an element that a link or palette action targets with `#<id>`: once it renders
 * under that hash, it scrolls into view and its first field gets the focus. What loads above it
 * afterwards does not push it away, until the author does something.
 */
export function useAnchor(id: string) {
  const { hash, key } = useLocation()
  const ref = useCallback(
    (el: HTMLElement | null) => {
      if (!el || hash !== `#${id}`) return
      const show = () => el.scrollIntoView({ block: 'start' })
      show()
      el.querySelector<HTMLElement>('input, textarea, select, button')?.focus({ preventScroll: true })
      const observer = new ResizeObserver(show)
      if (el.parentElement) observer.observe(el.parentElement)
      const end = () => {
        observer.disconnect()
        window.clearTimeout(timer)
        TAKES_OVER.forEach((event) => window.removeEventListener(event, end))
      }
      const timer = window.setTimeout(end, SETTLE_MS)
      TAKES_OVER.forEach((event) => window.addEventListener(event, end, { passive: true }))
      return end
    },
    // `key` repeats the scroll when the same action runs again
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [hash, id, key],
  )
  return { id, ref }
}
