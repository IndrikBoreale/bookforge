import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { useBlocker, useLocation, type BlockerFunction } from 'react-router-dom'
import { ErrorMessage } from '../ErrorMessage'

type Props = {
  /** There is input that would be lost. Must become false once it is saved. */
  dirty: boolean
  /** A request runs that saves or replaces the input: nothing can be saved until it is done. */
  busy: boolean
  /** Saves everything; rejects if a part of it failed. */
  onSave: () => Promise<unknown>
}

/**
 * Asks before unsaved input is lost: with a dialog when the author leaves the page (its path, not
 * the parameters of the address) inside the app, with the browser's own question on reload and close.
 * For any form with a "save"; the router knows only one question at a time, so render one per page.
 */
export default function LeaveGuard({ dirty, busy, onSave }: Props) {
  // The page of the form. After leaving, the old view may stay until the next page has loaded: then
  // the question is answered, and neither the router nor the browser asks again.
  const { pathname } = useLocation()
  const [home] = useState(pathname)
  const field = useLastField()

  const shouldBlock = useCallback<BlockerFunction>(
    ({ currentLocation, nextLocation }) => dirty && currentLocation.pathname === home && nextLocation.pathname !== home,
    [dirty, home],
  )
  const blocker = useBlocker(shouldBlock)

  // Everything is saved, by the dialog or by a request that was still running: go on
  useEffect(() => {
    if (blocker.state === 'blocked' && !dirty) blocker.proceed()
  }, [blocker, dirty])

  const armed = dirty && pathname === home
  useEffect(() => {
    if (!armed) return
    const ask = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [armed])

  if (blocker.state !== 'blocked') return null
  return <LeaveDialog busy={busy} field={field} onSave={onSave} onDiscard={blocker.proceed} onStay={blocker.reset} />
}

/** The field the author typed in last. A clicked link takes the focus, "stay" gives it back. */
function useLastField() {
  const field = useRef<HTMLElement | null>(null)
  useEffect(() => {
    const remember = ({ target }: Event) => {
      if (target instanceof HTMLElement && target.matches('input, textarea') && !target.closest('dialog')) field.current = target
    }
    document.addEventListener('focusin', remember)
    return () => document.removeEventListener('focusin', remember)
  }, [])
  return field
}

type DialogProps = Pick<Props, 'busy' | 'onSave'> & {
  field: RefObject<HTMLElement | null>
  onDiscard: () => void
  onStay: () => void
}

function LeaveDialog({ busy, field, onSave, onDiscard, onStay }: DialogProps) {
  const { t } = useTranslation()
  const id = useId()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const stayRef = useRef<HTMLButtonElement>(null)
  const [error, setError] = useState<unknown>(null)

  useLayoutEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    stayRef.current?.focus()
    return () => {
      dialog?.close()
      // eslint-disable-next-line react-hooks/exhaustive-deps -- the field at that time
      if (field.current?.isConnected) field.current.focus({ preventScroll: true })
    }
  }, [field])

  async function save() {
    setError(null)
    try {
      await onSave()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="leave-dialog"
      role="alertdialog"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-text`}
      onCancel={(e) => {
        e.preventDefault()
        onStay()
      }}
      // The second click of a double click on a link lands beside the dialog
      onClick={(e) => e.target === dialogRef.current && e.detail < 2 && onStay()}
      // No shortcut of the page (Ctrl+K) works behind the dialog
      onKeyDown={(e) => e.stopPropagation()}
    >
      <div className="stack">
        <h3 id={`${id}-title`}>{t('leave.title')}</h3>
        <p id={`${id}-text`} role="status">{t(busy ? 'leave.busy' : 'leave.text')}</p>
        <ErrorMessage error={error} />
        <div className="row spread">
          <button type="button" className="danger" onClick={onDiscard}>
            {t('leave.discard')}
          </button>
          <div className="row">
            <button ref={stayRef} type="button" className="secondary" onClick={onStay}>
              {t('leave.stay')}
            </button>
            <button type="button" disabled={busy} onClick={() => void save()}>
              {t('leave.save')}
            </button>
          </div>
        </div>
      </div>
    </dialog>
  )
}
