import { cloneElement, useEffect, useId, useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Info } from 'lucide-react'

/**
 * Info icon with a short explanation. The popover opens on hover and focus; a click (or tap)
 * pins it open, Esc (also while only hovered) and leaving the button close it. The text is always linked to the
 * button via aria-describedby, so screen readers read it on focus. When it opens, the popover
 * is shifted sideways to stay inside the viewport and flips above the icon if there is no
 * room below.
 */
export default function InfoTip({ text, label }: { text: ReactNode; label?: string }) {
  const { t } = useTranslation()
  const id = useId()
  const [shown, setShown] = useState(false)
  const [pinned, setPinned] = useState(false)
  const close = () => {
    setShown(false)
    setPinned(false)
  }
  const open = shown || pinned
  const popRef = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    if (open && popRef.current) placeInViewport(popRef.current)
  }, [open, text])
  // Esc also closes a popover opened by hover only, without moving the pointer (WCAG 1.4.13)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])
  return (
    <span className="infotip" onMouseEnter={() => setShown(true)} onMouseLeave={() => setShown(false)}>
      <button
        type="button"
        className="infotip-button"
        aria-label={label ?? t('ui.moreInfo')}
        aria-describedby={id}
        aria-expanded={open}
        onFocus={() => setShown(true)}
        onBlur={close}
        onClick={(e) => {
          e.preventDefault()
          setPinned((p) => !p)
        }}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && open) {
            e.stopPropagation()
            close()
          }
        }}
      >
        <Info size={14} aria-hidden />
      </button>
      <span ref={popRef} role="tooltip" id={id} className="infotip-pop" hidden={!open}>
        {text}
      </span>
    </span>
  )
}

const EDGE = 8

/** Measures the open popover at its default spot (centred below the icon) and moves it into view. */
function placeInViewport(pop: HTMLElement) {
  pop.style.setProperty('--infotip-dx', '0px')
  delete pop.dataset.side
  const r = pop.getBoundingClientRect()
  const vw = document.documentElement.clientWidth
  let dx = 0
  if (r.right > vw - EDGE) dx = vw - EDGE - r.right
  if (r.left + dx < EDGE) dx = EDGE - r.left
  pop.style.setProperty('--infotip-dx', `${Math.round(dx)}px`)
  const anchor = pop.parentElement?.getBoundingClientRect()
  if (anchor && r.bottom > window.innerHeight - EDGE && anchor.top - r.height - 4 >= EDGE) pop.dataset.side = 'above'
}

/**
 * Form field with a label and an info icon. The icon stays outside the <label>, so the label
 * keeps naming its control (a button inside a label would take over the label).
 */
export function TipField({ label, tip, children }: { label: ReactNode; tip: ReactNode; children: ReactElement<{ id?: string }> }) {
  const id = useId()
  return (
    <div className="tip-field">
      <span className="tip-field-head">
        <label htmlFor={id}>{label}</label>
        <InfoTip text={tip} />
      </span>
      {cloneElement(children, { id })}
    </div>
  )
}
