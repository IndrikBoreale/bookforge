import { cloneElement, useId, useState, type ReactElement, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Info } from 'lucide-react'

/**
 * Info icon with a short explanation. The popover opens on hover and focus; a click (or tap)
 * pins it open, Esc and leaving the button close it. The text is always linked to the
 * button via aria-describedby, so screen readers read it on focus.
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
      <span role="tooltip" id={id} className="infotip-pop" hidden={!open}>
        {text}
      </span>
    </span>
  )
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
