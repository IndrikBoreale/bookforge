import { useState, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { readOpen, storeOpen } from '../../useRememberedOpen'
import InfoTip from './InfoTip'

/** Card that folds to its heading. The open state is remembered per `id` in localStorage. */
export default function Collapsible({
  id,
  title,
  defaultOpen = false,
  tip,
  actions,
  onClose,
  children,
}: {
  id: string
  title: ReactNode
  defaultOpen?: boolean
  /** Short explanation shown as an info icon next to the heading (outside the toggle button) */
  tip?: ReactNode
  /** Shown next to the heading, e.g. a run button; clicks do not toggle the card */
  actions?: ReactNode
  /** The card is open as long as it is shown, and its heading closes it instead of folding it */
  onClose?: () => void
  children: ReactNode
}) {
  const [unfolded, setOpen] = useState(() => readOpen(id, defaultOpen))
  const open = unfolded || !!onClose
  const toggle = (next: boolean) => {
    if (onClose) return onClose()
    setOpen(next)
    storeOpen(id, next)
  }
  return (
    <section className={`card collapsible${open ? ' open' : ''}`}>
      <div className="collapsible-head">
        <span className="collapsible-title">
          <button type="button" className="collapsible-toggle" aria-expanded={open} onClick={() => toggle(!open)}>
            <ChevronRight size={16} aria-hidden />
            <h3>{title}</h3>
          </button>
          {tip && <InfoTip text={tip} />}
        </span>
        {actions}
      </div>
      {/* Stays mounted while folded, so running panels (autopilot) keep their state */}
      <div className="stack collapsible-body" hidden={!open}>
        {children}
      </div>
    </section>
  )
}
