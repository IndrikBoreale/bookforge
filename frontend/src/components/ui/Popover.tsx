import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

/**
 * A button that opens a small panel below it, e.g. the settings of a tool. Esc and a click
 * outside close it; Esc returns the focus to the button. The content stays mounted while closed,
 * so unsaved form input survives closing.
 */
export default function Popover({ label, icon, children }: { label: string; icon: ReactNode; children: ReactNode }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLSpanElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      setOpen(false)
      buttonRef.current?.focus()
    }
    document.addEventListener('mousedown', onDown)
    wrapRef.current?.addEventListener('keydown', onKey)
    const wrap = wrapRef.current
    return () => {
      document.removeEventListener('mousedown', onDown)
      wrap?.removeEventListener('keydown', onKey)
    }
  }, [open])
  return (
    <span className="popover" ref={wrapRef}>
      <button
        ref={buttonRef}
        type="button"
        className="small secondary icon-button"
        aria-label={label}
        title={label}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        {icon}
      </button>
      <div id={id} role="group" aria-label={label} className="popover-pop card stack" hidden={!open}>
        {children}
      </div>
    </span>
  )
}
