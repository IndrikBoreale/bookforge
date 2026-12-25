import { useRef, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { CrudList } from '../useCrudList'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'

type Props<Item extends { id: number; proposed?: boolean }, Draft extends object, Payload extends object> = {
  items: Item[]
  /** A request replaces entries: an open one cannot be saved until it is done. */
  locked?: boolean
  list: CrudList<Item, Draft, Payload>
  /** Bold name in the item head; also used in the delete question. */
  name: (item: Item) => string
  /** Controls after the name, e.g. a status select. */
  head?: (item: Item) => ReactNode
  /** Details below the head. */
  body: (item: Item) => ReactNode
  /** Form fields, used for adding and for inline editing. */
  form: (draft: Draft, onChange: (patch: Partial<Draft>) => void) => ReactNode
  /** Confirms a proposed item ("Confirm" button next to the proposed badge). */
  confirm: (item: Item) => void
  empty: string
  addLabel: string
  /** Delete question with `{{name}}`. */
  deleteKey: string
}

/**
 * A list of items with inline edit, delete (after a question), a "proposed" badge with
 * Confirm and an add form below; the state comes from `useCrudList`.
 */
export default function EditableList<Item extends { id: number; proposed?: boolean }, Draft extends object, Payload extends object>({
  items,
  locked = false,
  list,
  name,
  head,
  body,
  form,
  confirm: confirmItem,
  empty,
  addLabel,
  deleteKey,
}: Props<Item, Draft, Payload>) {
  const { t } = useTranslation()
  const { editing } = list
  const editForm = useRef<HTMLFormElement>(null)
  const addForm = useRef<HTMLFormElement>(null)
  // An entry that was replaced meanwhile took its form along
  const open = items.some((item) => item.id === editing?.id)
  const edit = list.unsaved.editing
  useUnsavedInput({ ...edit, dirty: open && edit.dirty, busy: edit.busy || locked, form: editForm })
  useUnsavedInput({ ...list.unsaved.draft, form: addForm })
  return (
    <>
      <ErrorMessage error={list.error} />
      {items.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : (
        <ul className="entity-list">
          {items.map((item) => (
            <li key={item.id} className={item.proposed ? 'proposed' : ''}>
              {editing?.id === item.id ? (
                <form ref={editForm} className="stack" onSubmit={(e) => void list.saveEdit(e)}>
                  {form(editing.draft, list.changeEditing)}
                  <div className="row">
                    <button type="submit" className="small">
                      {t('common.save')}
                    </button>
                    <button type="button" className="small secondary" onClick={list.cancelEdit}>
                      {t('common.cancel')}
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  <div className="entity-head">
                    <strong>{name(item)}</strong>
                    {head?.(item)}
                    {item.proposed && <span className="badge proposed">{t('common.proposed')}</span>}
                  </div>
                  {body(item)}
                  <div className="row">
                    {item.proposed && (
                      <button className="small" onClick={() => confirmItem(item)}>
                        {t('common.confirm')}
                      </button>
                    )}
                    <button className="small secondary" onClick={() => list.startEdit(item)}>
                      {t('common.edit')}
                    </button>
                    <button
                      className="small danger"
                      onClick={() => {
                        if (confirm(t(deleteKey, { name: name(item) }))) list.remove(item)
                      }}
                    >
                      {t('common.delete')}
                    </button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <form ref={addForm} className="stack" onSubmit={(e) => void list.add(e)}>
        {form(list.draft, list.changeDraft)}
        <div className="row">
          <button type="submit">{addLabel}</button>
        </div>
      </form>
    </>
  )
}
