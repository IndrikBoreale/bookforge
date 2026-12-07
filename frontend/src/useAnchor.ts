import { useCallback } from 'react'
import { useLocation } from 'react-router-dom'

/**
 * Props for an element that a link or palette action targets with `#<id>`: once it renders
 * under that hash, it scrolls into view and its first field gets the focus.
 */
export function useAnchor(id: string) {
  const { hash, key } = useLocation()
  const ref = useCallback(
    (el: HTMLElement | null) => {
      if (!el || hash !== `#${id}`) return
      el.scrollIntoView({ block: 'start' })
      el.querySelector<HTMLElement>('input, textarea, select, button')?.focus({ preventScroll: true })
    },
    // `key` repeats the scroll when the same action runs again
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [hash, id, key],
  )
  return { id, ref }
}
