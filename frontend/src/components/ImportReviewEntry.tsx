import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { ReviewEntry } from '../bookImportApi'
import type { ReviewDraft } from '../useImportReview'

/** One proposal on the review page: whether to accept it, and its name, aliases and description,
 * which can be edited in place. */
export default function ImportReviewEntry({
  entry,
  draft,
  selected,
  changed,
  onSelect,
  onEdit,
  onReset,
}: {
  entry: ReviewEntry
  /** The entry as it would be accepted. */
  draft: ReviewDraft
  selected: boolean
  changed: boolean
  onSelect: (selected: boolean) => void
  onEdit: (patch: Partial<ReviewDraft>) => void
  onReset: () => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const [editing, setEditing] = useState(false)
  const nameless = !draft.name.trim()

  return (
    <li className={`import-review-entry${selected ? '' : ' rejected'}`}>
      <input id={id} type="checkbox" checked={selected} onChange={(e) => onSelect(e.target.checked)} />
      <div>
        <div className="entity-head">
          <label htmlFor={id}>
            <strong>{draft.name || entry.name}</strong>
          </label>
          {draft.aliasText && <span className="muted">({draft.aliasText})</span>}
          {entry.first_chapter && <span className="muted">{t('importReview.fromChapter', { number: entry.first_chapter })}</span>}
          {changed && <span className="badge">{t('importReview.changed')}</span>}
        </div>
        {editing ? (
          <div className="stack entity-form">
            <label>
              {t('bible.name')}
              {/* A rejected entry needs no name */}
              <input value={draft.name} required={selected} pattern=".*\S.*" maxLength={120} onChange={(e) => onEdit({ name: e.target.value })} />
            </label>
            <label>
              {t('bible.aliases')}
              <input value={draft.aliasText} placeholder={t('bible.aliasesPlaceholder')} onChange={(e) => onEdit({ aliasText: e.target.value })} />
            </label>
            <label>
              {t('bible.description')}
              <textarea rows={3} value={draft.description} onChange={(e) => onEdit({ description: e.target.value })} />
            </label>
          </div>
        ) : (
          draft.description && <p>{draft.description}</p>
        )}
        <div className="row">
          <button type="button" className="small secondary" aria-expanded={editing} disabled={editing && nameless} onClick={() => setEditing(!editing)}>
            {t(editing ? 'importReview.closeEdit' : 'common.edit')}
          </button>
          {changed && (
            <button type="button" className="small secondary" onClick={onReset}>
              {t('importReview.undo')}
            </button>
          )}
        </div>
      </div>
    </li>
  )
}
