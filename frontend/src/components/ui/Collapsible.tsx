import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { useAnchor } from '../../useAnchor'
import { useRememberedOpen, type Reason } from '../../useRememberedOpen'
import InfoTip from './InfoTip'
import InputScope from './InputScope'

/**
 * Card that folds to its heading. The open state is remembered per `id` in localStorage. A link to
 * `#<id>`, a new one of the `reasons` (e.g. a failed save) and a field that cannot be saved as it is
 * open it by themselves; only the author closes it, and its heading then says if input in it is not saved.
 */
export default function Collapsible({
  id,
  title,
  defaultOpen = false,
  inner = false,
  state,
  reasons = [],
  unsaved = false,
  tip,
  actions,
  onClose,
  children,
}: {
  id: string
  title: ReactNode
  defaultOpen?: boolean
  /** A section inside a card, not a card of its own */
  inner?: boolean
  /** What is set inside, in a few words, shown next to the heading */
  state?: ReactNode
  /** Reasons to open by itself (`useRememberedOpen`), always the same number of them */
  reasons?: Reason[]
  /** Unsaved input of a form that the component around the section registers; forms further inside are noticed */
  unsaved?: boolean
  /** Short explanation shown as an info icon next to the heading (outside the toggle button) */
  tip?: ReactNode
  /** Shown next to the heading, e.g. a run button; clicks do not toggle the card */
  actions?: ReactNode
  /** The card is open as long as it is shown, and its heading closes it instead of folding it. Once
   * that is over it stays open, also if the author had folded it before. */
  onClose?: () => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  const { hash, key } = useLocation()
  const anchor = useAnchor(id)
  const [dirty, setDirty] = useState(false)
  const [invalid, setInvalid] = useState(0)
  const [unfolded, toggle] = useRememberedOpen(id, [hash === `#${id}` && key, invalid, !!onClose, ...reasons], defaultOpen)
  const open = unfolded || !!onClose
  const Heading = inner ? 'h4' : 'h3'
  return (
    <section
      className={`${inner ? '' : 'card '}collapsible${open ? ' open' : ''}`}
      // Before a save: the browser or the question on leaving found a field it cannot accept
      onInvalidCapture={() => setInvalid((n) => n + 1)}
      {...anchor}
    >
      <div className="collapsible-head">
        <span className="collapsible-title">
          <button type="button" className="collapsible-toggle" aria-expanded={open} onClick={() => (onClose ? onClose() : toggle(!open))}>
            <ChevronRight size={16} aria-hidden />
            <Heading>{title}</Heading>
            {state && <span className="collapsible-state">{state}</span>}
            {!open && (dirty || unsaved) && <span className="collapsible-unsaved">{t('workspace.rail.unsaved')}</span>}
          </button>
          {tip && <InfoTip text={tip} />}
        </span>
        {actions}
      </div>
      {/* Stays mounted while folded, so running panels (autopilot) keep their state */}
      <div className="stack collapsible-body" hidden={!open}>
        <InputScope onChange={setDirty}>{children}</InputScope>
      </div>
    </section>
  )
}
