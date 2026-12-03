import { useState, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

const KEY = 'bookforge.panel.'

function stored(id: string, fallback: boolean) {
  try {
    const v = localStorage.getItem(KEY + id)
    return v === null ? fallback : v === '1'
  } catch {
    return fallback
  }
}

/** Card that folds to its heading. The open state is remembered per `id` in localStorage. */
export default function Collapsible({
  id,
  title,
  defaultOpen = false,
  actions,
  children,
}: {
  id: string
  title: ReactNode
  defaultOpen?: boolean
  /** Shown next to the heading, e.g. a run button; clicks do not toggle the card */
  actions?: ReactNode
  children: ReactNode
}) {
  const [open, setOpen] = useState(() => stored(id, defaultOpen))
  const toggle = (next: boolean) => {
    setOpen(next)
    try {
      localStorage.setItem(KEY + id, next ? '1' : '0')
    } catch {
      // localStorage not available
    }
  }
  return (
    <section className={`card collapsible${open ? ' open' : ''}`}>
      <div className="collapsible-head">
        <button type="button" className="collapsible-toggle" aria-expanded={open} onClick={() => toggle(!open)}>
          <ChevronRight size={16} aria-hidden />
          <h3>{title}</h3>
        </button>
        {actions}
      </div>
      {/* Stays mounted while folded, so running panels (autopilot) keep their state */}
      <div className="stack collapsible-body" hidden={!open}>
        {children}
      </div>
    </section>
  )
}
