import { useEffect, useState } from 'react'
import { chaptersApi, type ContextPart, type ContextReport } from '../chaptersApi'

/** Loads what Claude receives for a draft; reloads when the excluded parts change (M25). */
export function useDraftContext(slug: string, number: number, exclude: ContextPart[], enabled: boolean) {
  const [report, setReport] = useState<ContextReport | null>(null)
  const key = exclude.join(',')
  useEffect(() => {
    if (!enabled) return
    let active = true
    chaptersApi
      .draftContext(slug, number, key ? (key.split(',') as ContextPart[]) : [])
      .then((r) => active && setReport(r))
      // Only an insight; drafting works without it
      .catch(() => active && setReport(null))
    return () => {
      active = false
    }
  }, [slug, number, key, enabled])
  return enabled ? report : null
}
