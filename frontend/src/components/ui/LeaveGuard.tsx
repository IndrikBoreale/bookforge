import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { useBlocker, useNavigate, type BlockerFunction } from 'react-router-dom'
import { ErrorMessage } from '../ErrorMessage'
import { useHistoryDistance } from './useHistoryDistance'

type Props = {
  /** There is input that would be lost. Must become false once it is saved. */
  dirty: boolean
  /** A request runs that saves or replaces the input: nothing can be saved until it is done. */
  busy: boolean
  /** Saves everything; rejects if a part of it failed. Null if there is only input nothing stores. */
  onSave: (() => Promise<unknown>) | null
  /** There is input that nothing stores, e.g. feedback for Claude: it is lost either way. */
  notStored: boolean
  /** Puts the saved values back, so `dirty` becomes false: nothing may store the input any more. */
  onDiscard: () => void
  /** The author stays, maybe while `onSave` is still running. */
  onStay: () => void
  /** The question opens, or is over: the author stays or has left. */
  onAsking: (now: boolean) => void
}

/**
 * Asks before unsaved input is lost: with a dialog when the author leaves the page (its path, not
 * the parameters of the address) inside the app, with the browser's own question on reload and close.
 * Only `UnsavedInputGuard` renders it, forms register with `useUnsavedInput`: the router knows only
 * one question at a time.
 */
export default function LeaveGuard({ dirty, onStay, onAsking, ...dialog }: Props) {
  const field = useLastField()
  const navigate = useNavigate()
  const { stepBlocked, whenSettled } = useHistoryDistance()

  const shouldBlock = useCallback<BlockerFunction>(
    ({ currentLocation, nextLocation, historyAction }) => {
      const block = dirty && currentLocation.pathname !== nextLocation.pathname
      if (block && historyAction === 'POP') stepBlocked()
      return block
    },
    [dirty, stepBlocked],
  )
  const blocker = useBlocker(shouldBlock)
  const asking = blocker.state !== 'unblocked' // also while the next page still loads
  const latestOnAsking = useRef(onAsking)
  useLayoutEffect(() => {
    latestOnAsking.current = onAsking
  })
  useLayoutEffect(() => {
    if (!asking) return
    latestOnAsking.current(true)
    return () => latestOnAsking.current(false)
  }, [asking])

  // Everything is discarded or saved, by the dialog or by a request that was still running: go on.
  // The old view may stay until the next page has loaded, but there is nothing left to ask about.
  useEffect(() => {
    if (blocker.state !== 'blocked' || dirty) return
    whenSettled((away) => {
      if (!away) return blocker.proceed()
      // Several quick steps: the history already is where they lead, only the page is not
      blocker.reset()
      void navigate(window.location.href.slice(window.location.origin.length), { replace: true })
    })
  }, [blocker, dirty, navigate, whenSettled])

  useEffect(() => {
    if (!dirty) return
    const ask = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [dirty])

  if (blocker.state !== 'blocked') return null
  const stay = () => {
    blocker.reset()
    whenSettled((away) => away && history.go(away))
    onStay()
  }
  return <LeaveDialog {...dialog} field={field} onStay={stay} />
}

type Field = { el: HTMLInputElement | HTMLTextAreaElement; start: number | null; end: number | null }

/** The field the author typed in last and its cursor. A clicked link or the dialog takes both. */
function useLastField() {
  const field = useRef<Field | null>(null)
  useEffect(() => {
    const remember = ({ target: el }: Event) => {
      if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) || el.closest('dialog')) return
      field.current = { el, start: el.selectionStart, end: el.selectionEnd }
    }
    document.addEventListener('focusout', remember)
    return () => document.removeEventListener('focusout', remember)
  }, [])
  return field
}

/** Back to the field, so the author types on where they were. */
function returnTo({ el, start, end }: Field) {
  if (!el.isConnected) return
  // A click in the dialog leaves the selection there: the field would look focused and take no keys.
  // Restoring the cursor does the same, but a number field has none.
  getSelection()?.removeAllRanges()
  el.focus({ preventScroll: true })
  // Also after a field that selects its text on focus
  if (start !== null) el.setSelectionRange(start, end)
}

type DialogProps = Omit<Props, 'dirty' | 'onAsking'> & { field: RefObject<Field | null> }

function LeaveDialog({ busy, notStored, field, onSave, onDiscard, onStay }: DialogProps) {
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
      if (field.current) returnTo(field.current)
    }
  }, [field])

  async function save(store: () => Promise<unknown>) {
    setError(null)
    stayRef.current?.focus() // the button is disabled while saving and would drop the focus
    try {
      await store()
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
      // The browser can close a dialog on its own; then the question is over as well
      onClose={() => dialogRef.current && !dialogRef.current.open && onStay()}
      // The second click of the double click that opened the question must not answer it
      onClickCapture={(e) => e.detail > 1 && e.stopPropagation()}
      onClick={(e) => e.target === dialogRef.current && onStay()}
      // No shortcut of the page (Ctrl+K) works behind the dialog
      onKeyDown={(e) => e.stopPropagation()}
    >
      <div className="stack">
        <h3 id={`${id}-title`}>{t('leave.title')}</h3>
        <div id={`${id}-text`} className="stack" role="status">
          {onSave && <p>{t(busy ? 'leave.busy' : 'leave.text')}</p>}
          {notStored && <p>{t('leave.notStored')}</p>}
        </div>
        <ErrorMessage error={error} />
        <div className="row spread">
          <button type="button" className="danger" onClick={onDiscard}>
            {t(onSave ? 'leave.discard' : 'leave.anyway')}
          </button>
          <div className="row">
            <button ref={stayRef} type="button" className="secondary" onClick={onStay}>
              {t('leave.stay')}
            </button>
            {onSave && (
              <button type="button" disabled={busy} onClick={() => void save(onSave)}>
                {t('leave.save')}
              </button>
            )}
          </div>
        </div>
      </div>
    </dialog>
  )
}
