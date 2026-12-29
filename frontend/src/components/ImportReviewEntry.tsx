import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { ReviewDraft, ReviewRow } from '../useImportReview'

/** One proposal on the review page: whether to accept it, and its name, aliases and description,
 * which can be edited in place. One that was merged from several can be taken apart again; of an entry
 * of the series only the description changes. */
export default function ImportReviewEntry({
  entry,
  draft,
  selected,
  changed,
  onSelect,
  onEdit,
  onReset,
  withType,
  onSeparate,
  onJoin,
}: {
  entry: ReviewRow
  /** The entry as it would be accepted. */
  draft: ReviewDraft
  selected: boolean
  changed: boolean
  onSelect: (selected: boolean) => void
  onEdit: (patch: Partial<ReviewDraft>) => void
  onReset: () => void
  /** The group holds several types */
  withType: boolean
  onSeparate: () => void
  onJoin: (first: number) => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const [editing, setEditing] = useState(false)
  const { merged_from: sources, apartFrom, before } = entry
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
          {withType && <span className="muted">{t(`entityType.${entry.type}`)}</span>}
          {entry.first_chapter && <span className="muted">{t('importReview.fromChapter', { number: entry.first_chapter })}</span>}
          {changed && <span className="badge">{t('importReview.changed')}</span>}
        </div>
        {sources.length > 0 && (
          <p className="small-text muted">{t('importReview.mergedFrom', { names: sources.map(({ name }) => name).join(', ') })}</p>
        )}
        {before !== undefined && <p className="muted">{t('importReview.before', { text: before || t('importReview.noDescription') })}</p>}
        {editing ? (
          <div className="stack entity-form">
            {before === undefined && (
              <>
                <label>
                  {t('bible.name')}
                  {/* A rejected entry needs no name */}
                  <input value={draft.name} required={selected} pattern=".*\S.*" maxLength={120} onChange={(e) => onEdit({ name: e.target.value })} />
                </label>
                <label>
                  {t('bible.aliases')}
                  <input value={draft.aliasText} placeholder={t('bible.aliasesPlaceholder')} onChange={(e) => onEdit({ aliasText: e.target.value })} />
                </label>
              </>
            )}
            <label>
              {t('bible.description')}
              <textarea rows={3} value={draft.description} onChange={(e) => onEdit({ description: e.target.value })} />
            </label>
          </div>
        ) : (
          draft.description && <p>{before === undefined ? draft.description : t('importReview.after', { text: draft.description })}</p>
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
          {sources.length > 0 && (
            <button type="button" className="small secondary" onClick={onSeparate}>
              {t('importReview.separate')}
            </button>
          )}
          {apartFrom !== undefined && (
            <button type="button" className="small secondary" onClick={() => onJoin(apartFrom)}>
              {t('importReview.join')}
            </button>
          )}
        </div>
      </div>
    </li>
  )
}
