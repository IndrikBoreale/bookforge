import { useRef, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ENTITY_TYPES, type EntityType } from '../bibleApi'
import type { EntityDraft } from '../entityDraft'
import { useUnsavedInput, type UnsavedInput } from '../useUnsavedInput'

type Props = {
  /** `unsavedForm` of the list. */
  unsaved: UnsavedInput
  /** The entry is being saved: the form closes then, so it takes no input meanwhile. */
  saving: boolean
  draft: EntityDraft
  onChange: (patch: Partial<EntityDraft>) => void
  onSave: (e: FormEvent) => void
  onCancel: () => void
  /** One more field in the first row, after the name (first chapter, first volume). */
  extra: ReactNode
  /** Fields below the description. */
  children?: ReactNode
}

/**
 * An add/edit form at the top of a Story Bible list (book and series): type, name, aliases,
 * description, Save and Cancel. State from `useCrudList` (one of its `forms`).
 */
export default function EntityFormFields({ unsaved, saving, draft, onChange, onSave, onCancel, extra, children }: Props) {
  const { t } = useTranslation()
  const ref = useRef<HTMLFormElement>(null)
  useUnsavedInput({ ...unsaved, form: ref })
  return (
    <form ref={ref} inert={saving} className="stack entity-form" onSubmit={onSave}>
      <div className="row">
        <label>
          {t('bible.type')}
          <select value={draft.type} onChange={(e) => onChange({ type: e.target.value as EntityType })}>
            {ENTITY_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`entityType.${type}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="grow">
          {t('bible.name')}
          <input value={draft.name} onChange={(e) => onChange({ name: e.target.value })} required />
        </label>
        {extra}
      </div>
      <label>
        {t('bible.aliases')}
        <input
          placeholder={t('bible.aliasesPlaceholder')}
          value={draft.aliasText}
          onChange={(e) => onChange({ aliasText: e.target.value })}
        />
      </label>
      <label>
        {t('bible.description')}
        <textarea rows={3} value={draft.description} onChange={(e) => onChange({ description: e.target.value })} />
      </label>
      {children}
      <div className="row">
        <button type="submit">{t('common.save')}</button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
}

/** Head of a Bible entry: type badge, name, aliases, then `children` (more badges). */
export function EntityHead({
  entity,
  children,
}: {
  entity: { type: EntityType; name: string; aliases: string[] }
  children?: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div className="entity-head">
      <span className="badge">{t(`entityType.${entity.type}`)}</span>
      <strong>{entity.name}</strong>
      {entity.aliases.length > 0 && <span className="muted">({entity.aliases.join(', ')})</span>}
      {children}
    </div>
  )
}
