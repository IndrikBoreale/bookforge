import { useEffect, useState } from 'react'
import { chaptersApi, type ContextPart, type ContextReport } from '../chaptersApi'

const CHANGED = 'bookforge:draft-context-changed'

/** Tell open context inspectors that a chapter's context changed (e.g. a clarifying answer, M26). */
export function draftContextChanged(slug: string, number: number) {
  window.dispatchEvent(new CustomEvent(CHANGED, { detail: `${slug}/${number}` }))
}

/** Loads what Claude receives for a draft; reloads when the excluded parts or the context change (M25). */
export function useDraftContext(slug: string, number: number, exclude: ContextPart[], enabled: boolean) {
  const [report, setReport] = useState<ContextReport | null>(null)
  const [version, setVersion] = useState(0)
  const key = exclude.join(',')
  useEffect(() => {
    const onChange = (e: Event) => {
      if ((e as CustomEvent<string>).detail === `${slug}/${number}`) setVersion((v) => v + 1)
    }
    window.addEventListener(CHANGED, onChange)
    return () => window.removeEventListener(CHANGED, onChange)
  }, [slug, number])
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
  }, [slug, number, key, enabled, version])
  return enabled ? report : null
}
