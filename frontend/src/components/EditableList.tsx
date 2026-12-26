import { useRef, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { CrudList } from '../useCrudList'
import { useUnsavedInput, type UnsavedInput } from '../useUnsavedInput'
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

/** The form of one entry; there may be several. */
function EditForm({ unsaved, locked, onSave, onCancel, children }: {
  unsaved: UnsavedInput
  locked: boolean
  onSave: (e: FormEvent) => void
  onCancel: () => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  const ref = useRef<HTMLFormElement>(null)
  useUnsavedInput({ ...unsaved, busy: unsaved.busy || locked, form: ref })
  return (
    <form ref={ref} className="stack" onSubmit={onSave}>
      {children}
      <div className="row">
        <button type="submit" className="small">
          {t('common.save')}
        </button>
        <button type="button" className="small secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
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
  const addForm = useRef<HTMLFormElement>(null)
  useUnsavedInput({ ...list.unsavedDraft, form: addForm })
  // An entry that was replaced meanwhile takes its form along
  const rows = items.map((item) => ({ item, editing: list.forms.find((open) => open.id === item.id) }))
  return (
    <>
      <ErrorMessage error={list.error} />
      {items.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : (
        <ul className="entity-list">
          {rows.map(({ item, editing }) => (
            <li key={item.id} className={item.proposed ? 'proposed' : ''}>
              {editing ? (
                <EditForm
                  unsaved={list.unsavedForm(editing)}
                  locked={locked}
                  onSave={(e) => void list.saveEdit(e, editing)}
                  onCancel={() => list.cancelEdit(item.id)}
                >
                  {form(editing.draft, (patch) => list.changeForm(item.id, patch))}
                </EditForm>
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
