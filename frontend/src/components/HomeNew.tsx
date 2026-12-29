import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { BookPlus, FileInput, Library, Plus, X } from 'lucide-react'
import { ask } from '../useLoss'
import InputScope from './ui/InputScope'
import Menu from './ui/Menu'

export type NewKind = 'book' | 'series' | 'import'
const NEW_LABELS = { book: 'home.new.book', series: 'home.new.series', import: 'backup.importHeading' } as const
const ICONS = { book: BookPlus, series: Library, import: FileInput }
const KINDS: NewKind[] = ['book', 'series', 'import']

/** The "New" button. It is the filled one only where nothing else on the page is. */
export function NewMenu({ filled, onChoose }: { filled: boolean; onChoose: (kind: NewKind) => void }) {
  const { t } = useTranslation()
  return (
    <Menu
      className={filled ? 'with-icon' : 'secondary with-icon'}
      items={KINDS.map((kind) => ({ key: kind, label: t(NEW_LABELS[kind]), icon: ICONS[kind], onSelect: () => onChoose(kind) }))}
    >
      <Plus size={16} aria-hidden />
      {t('home.new.button')}
    </Menu>
  )
}

/**
 * A form opened from the "New" menu. It stays until the author closes it, also when another one is
 * opened, and asks before typed input goes with it.
 */
export function NewEntry({
  kind,
  asked,
  onInput,
  onClose,
  children,
}: {
  kind: NewKind
  /** Another number each time the author chooses it in the menu: its first field gets the focus */
  asked: number
  onInput: () => void
  onClose: () => void
  /** The form; it tells while a request of it runs, whose result would be lost with the form */
  children: (onBusy: (busy: boolean) => void) => ReactNode
}) {
  const { t } = useTranslation()
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (asked) ref.current?.querySelector('input')?.focus()
  }, [asked])
  return (
    <div className="new-entry" ref={ref}>
      <InputScope
        onChange={(unsaved) => {
          setDirty(unsaved)
          if (unsaved) onInput()
        }}
      >
        {children(setBusy)}
      </InputScope>
      <button
        type="button"
        className="ghost icon-button"
        disabled={busy}
        aria-label={t('home.new.close', { name: t(NEW_LABELS[kind]) })}
        title={t('home.new.close', { name: t(NEW_LABELS[kind]) })}
        onClick={() => {
          if (ask(dirty ? t('home.new.confirmClose') : '')) onClose()
        }}
      >
        <X size={16} />
      </button>
    </div>
  )
}
