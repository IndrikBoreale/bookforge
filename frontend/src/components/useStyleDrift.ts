import { useEffect, useState } from 'react'
import { styleApi, type DriftReport } from '../styleApi'

// Paragraph scores from here on are shaded, and called far off
export const DRIFT_SHOWN = 0.5
export const DRIFT_FAR = 0.75

const DEBOUNCE_MS = 1500

/**
 * M28: style deviation per paragraph of the editor text, measured locally by the backend.
 * Recomputed 1.5 s after the author stops typing; a failed request keeps the last result
 * (it is a quiet hint, not worth an error message).
 */
export function useStyleDrift(slug: string, content: string, enabled: boolean): DriftReport | null {
  const [report, setReport] = useState<DriftReport | null>(null)

  useEffect(() => {
    if (!enabled || !content.trim()) return
    const abort = new AbortController()
    const timer = window.setTimeout(() => {
      styleApi
        .paragraphScores(slug, content, abort.signal)
        .then(setReport)
        .catch(() => undefined)
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      abort.abort()
    }
  }, [slug, content, enabled])

  if (!enabled || !report?.available) return null
  // Offsets of an older text are close enough while typing; the next result replaces them
  return report
}
