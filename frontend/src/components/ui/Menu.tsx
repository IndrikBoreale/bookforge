import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

export type MenuItem = {
  key: string
  label: string
  icon: LucideIcon
  onSelect: () => void
  disabled?: boolean
  /** Removes or deletes something */
  danger?: boolean
}

/**
 * A button with a list of actions. Keyboard: Enter, space or an arrow opens it, the arrows, Home and
 * End move, Esc closes and returns to the button. The focus is back on the button before an action
 * runs, so it is never lost with the list.
 */
export default function Menu({
  label,
  className,
  children,
  items,
}: {
  /** The name of the button and the list, if the button shows only an icon */
  label?: string
  className?: string
  children: ReactNode
  items: MenuItem[]
}) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLSpanElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  // Which entry gets the focus once the list is open
  const first = useRef<'first' | 'last'>('first')

  const entries = () => [...(wrapRef.current?.querySelectorAll<HTMLElement>('[role=menuitem]:not(:disabled)') ?? [])]

  useEffect(() => {
    if (!open) return
    entries().at(first.current === 'first' ? 0 : -1)?.focus()
    const onDown = (e: MouseEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  function show(at: 'first' | 'last') {
    first.current = at
    setOpen(true)
  }

  function close() {
    setOpen(false)
    buttonRef.current?.focus()
  }

  function onKeyDown(e: KeyboardEvent) {
    if (!open) {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
      e.preventDefault()
      return show(e.key === 'ArrowDown' ? 'first' : 'last')
    }
    if (e.key === 'Tab') return setOpen(false)
    const all = entries()
    const at = all.indexOf(document.activeElement as HTMLElement)
    const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: -1 }[e.key]
    if (e.key === 'Escape') close()
    else if (next === undefined) return
    else all.at(next % all.length)?.focus()
    e.preventDefault()
    e.stopPropagation()
  }

  return (
    <span className="menu" ref={wrapRef} onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        className={className}
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => (open ? setOpen(false) : show('first'))}
      >
        {children}
      </button>
      {open && (
        <div id={id} role="menu" aria-label={label} className="menu-list">
          {items.map(({ key, label: text, icon: Icon, onSelect, disabled, danger }) => (
            <button
              key={key}
              type="button"
              role="menuitem"
              tabIndex={-1}
              className={`ghost${danger ? ' warning-text' : ''}`}
              disabled={disabled}
              onClick={() => {
                close()
                onSelect()
              }}
            >
              <Icon size={16} aria-hidden />
              {text}
            </button>
          ))}
        </div>
      )}
    </span>
  )
}
