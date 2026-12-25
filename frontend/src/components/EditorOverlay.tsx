import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import type { ParagraphScore } from '../styleApi'
import { DRIFT_SHOWN } from './useStyleDrift'
import { markClass, type EditorMark } from './editorMarks'
import '../styles/editorInsight.css'


type Props = {
  editorRef: RefObject<HTMLTextAreaElement | null>
  content: string
  marks: EditorMark[]
  /** Index of the mark at the cursor; its card is shown next to it */
  active: number | null
  card: ReactNode
  onJump: (mark: EditorMark) => void
  /** Paragraphs that stray from the style profile, shaded in the strip */
  drift?: ParagraphScore[]
  /** Focus mode: keep the cursor line in the middle of the editor */
  typewriter?: boolean
  caret?: number | null
}

/** Top of the character at `offset` inside the backdrop's content (not its viewport). */
function offsetTop(backdrop: HTMLElement, offset: number): number | null {
  const walker = document.createTreeWalker(backdrop, NodeFilter.SHOW_TEXT)
  let left = offset
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const length = node.textContent?.length ?? 0
    if (left <= length) {
      const range = document.createRange()
      range.setStart(node, left)
      range.setEnd(node, Math.min(length, left + 1))
      const rect = range.getClientRects()[0] ?? range.getBoundingClientRect()
      return rect.top - backdrop.getBoundingClientRect().top + backdrop.scrollTop
    }
    left -= length
  }
  return null
}

const LINE_PX = 32

/** The editor got lower, e.g. because a tool opened below it: a cursor that was in sight stays in sight. */
function keepCursorInSight(el: HTMLTextAreaElement, backdrop: HTMLElement, heightBefore: number) {
  const line = offsetTop(backdrop, el.selectionStart)
  if (line === null) return
  const inside = line - el.scrollTop
  const onScreen = el.getBoundingClientRect().top + inside
  if (inside < 0 || inside > heightBefore || onScreen < 0 || onScreen > window.innerHeight) return
  if (inside + LINE_PX > el.clientHeight) el.scrollTop = line - el.clientHeight / 2
  el.scrollIntoView({ block: 'nearest' })
}

/**
 * M28: findings drawn behind the chapter textarea. A backdrop with the same font, size and
 * wrapping holds the text with <mark> spans (the text itself is transparent, the textarea
 * above shows it); its scroll follows the textarea. A strip on the right shows where the
 * findings are in the whole chapter.
 */
export default function EditorOverlay({ editorRef, content, marks, active, card, onJump, drift = [], typewriter = false, caret = null }: Props) {
  const { t } = useTranslation()
  const backdrop = useRef<HTMLDivElement | null>(null)
  const [scroll, setScroll] = useState(0)
  const [cardTop, setCardTop] = useState<number | null>(null)

  useEffect(() => {
    const el = editorRef.current
    if (!el) return
    const sync = () => {
      if (backdrop.current) backdrop.current.scrollTop = el.scrollTop
      setScroll(el.scrollTop)
    }
    sync()
    el.addEventListener('scroll', sync)
    return () => el.removeEventListener('scroll', sync)
  }, [editorRef])

  // Only a cursor the author has placed, not the one of an editor nobody has used yet
  const placed = useRef(false)
  useEffect(() => {
    if (caret !== null) placed.current = true
  }, [caret])
  useEffect(() => {
    const el = editorRef.current
    if (!el) return
    let height = el.clientHeight
    let byHand = el.style.height
    const observer = new ResizeObserver(() => {
      const before = height
      height = el.clientHeight
      // The author pulls the handle of the field: the browser writes that into its style
      const pulled = el.style.height !== byHand
      byHand = el.style.height
      if (pulled) return
      if (placed.current && height < before && backdrop.current) keepCursorInSight(el, backdrop.current, before)
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [editorRef])

  // Keep the backdrop aligned after the text changed (its height changes with it)
  useLayoutEffect(() => {
    if (backdrop.current && editorRef.current) backdrop.current.scrollTop = editorRef.current.scrollTop
  }, [content, editorRef])

  // Typewriter scrolling: the line being written stays in the middle while typing
  useLayoutEffect(() => {
    const el = editorRef.current
    if (!typewriter || caret === null || !el || !backdrop.current) return
    const top = offsetTop(backdrop.current, caret)
    if (top !== null) el.scrollTop = Math.max(0, top - el.clientHeight / 2)
  }, [typewriter, caret, content, editorRef])

  useLayoutEffect(() => {
    const el = active === null ? null : backdrop.current?.querySelector<HTMLElement>(`[data-mark="${active}"]`)
    setCardTop(el ? el.offsetTop + el.offsetHeight - scroll + 6 : null)
  }, [active, scroll, content])

  const length = Math.max(1, content.length)
  const shaded = drift.filter((p) => p.score >= DRIFT_SHOWN)
  const parts: ReactNode[] = []
  let at = 0
  marks.forEach((mark, i) => {
    if (mark.start > at) parts.push(content.slice(at, mark.start))
    parts.push(
      <mark key={i} data-mark={i} className={`${markClass(mark)}${i === active ? ' active' : ''}`}>
        {content.slice(mark.start, mark.end)}
      </mark>,
    )
    at = mark.end
  })
  parts.push(content.slice(at))
  // A trailing newline needs a character after it, or the backdrop ends one line short
  parts.push('​')

  return (
    <>
      <div ref={backdrop} className="editor editor-backdrop" tabIndex={-1} aria-hidden>
        {parts}
      </div>
      {(marks.length > 0 || shaded.length > 0) && (
        <div className="editor-strip" aria-label={t('editorInsight.strip', { count: marks.length })}>
          {shaded.map((p) => (
            <span
              key={p.start}
              className="strip-drift"
              style={{
                top: `${(p.start / length) * 100}%`,
                height: `${(Math.max(1, p.end - p.start) / length) * 100}%`,
                opacity: p.score,
              }}
            />
          ))}
          {marks.map((mark, i) => (
            <button
              key={i}
              type="button"
              className={`strip-mark ${markClass(mark)}`}
              style={{ top: `${(mark.start / length) * 100}%` }}
              title={t(mark.source === 'logic' ? 'editorInsight.logic' : `issueKind.${mark.issue.kind}`)}
              onClick={() => onJump(mark)}
            />
          ))}
        </div>
      )}
      {card && cardTop !== null && cardTop > 0 && (
        <div className="editor-card" style={{ top: cardTop }}>
          {card}
        </div>
      )}
    </>
  )
}
