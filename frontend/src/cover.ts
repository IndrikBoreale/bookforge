import { useEffect } from 'react'

// Placeholder of a book without a cover, and the news that a cover has changed.

/** Spreads similar slugs ("band-1", "band-2") over the whole range (FNV-1a with a final mix). */
function hash(text: string) {
  let h = 0x811c9dc5
  for (const char of text) h = Math.imul(h ^ (char.codePointAt(0) ?? 0), 0x01000193)
  h = Math.imul(h ^ (h >>> 16), 0x45d9f3b)
  return (h ^ (h >>> 16)) >>> 0
}

/**
 * Background of the placeholder: always the same for a book and different between books. Dark enough
 * for the white title in both themes: at least 5:1 for every hue.
 */
export function coverColor(slug: string) {
  const h = hash(slug)
  const lightness = [0.34, 0.43, 0.52][(h >>> 16) % 3]
  return `oklch(${lightness} 0.11 ${h % 360})`
}

export function initials(title: string) {
  const words = title.trim().split(/\s+/).filter(Boolean)
  return words
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('')
}

const CHANGED = 'bookforge:cover-changed'

/** Tells the parts of the page that load their own list of books, such as the sidebar. */
export function coverChanged() {
  window.dispatchEvent(new Event(CHANGED))
}

export function useCoverChanged(reload: () => unknown) {
  useEffect(() => {
    const onChange = () => void reload()
    window.addEventListener(CHANGED, onChange)
    return () => window.removeEventListener(CHANGED, onChange)
  }, [reload])
}
