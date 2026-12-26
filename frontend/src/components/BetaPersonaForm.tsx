import { useTranslation } from 'react-i18next'
import {
  FOCUS_VALUES,
  PATIENCE_VALUES,
  type Focus,
  type Patience,
  type Persona,
  type PersonaCreate,
} from '../betaReadersApi'
import { useEditForm } from '../useEditForm'

type Props = {
  initial?: Persona
  /** See `useUnsavedInput`. */
  scope?: string
  /** Another request replaces the persona. */
  locked?: boolean
  /** Stores the persona and closes the form; rejects if that failed. */
  onSave: (data: PersonaCreate) => Promise<unknown>
  onCancel: () => void
}

// Pet peeves are edited as text, one per line
const toDraft = (persona?: Persona) => ({
  name: persona?.name ?? '',
  age_group: persona?.age_group ?? '',
  portrait: persona?.portrait ?? '',
  reading_habits: persona?.reading_habits ?? '',
  genre_expectations: persona?.genre_expectations ?? '',
  focus: persona?.focus ?? [],
  peeves: (persona?.pet_peeves ?? []).join('\n'),
  patience: persona?.patience ?? ('medium' as Patience),
})

const toPersona = ({ peeves, ...draft }: ReturnType<typeof toDraft>) => ({
  ...draft,
  name: draft.name.trim(),
  // The order in which they were ticked means nothing
  focus: FOCUS_VALUES.filter((f) => draft.focus.includes(f)),
  pet_peeves: peeves
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean),
})

/** Form for creating or editing a reader persona. */
export default function BetaPersonaForm({ initial, scope, locked, onSave, onCancel }: Props) {
  const { t } = useTranslation()
  const { values, edit, busy, form } = useEditForm(
    toDraft(initial),
    (draft) => onSave({ ...toPersona(draft), active: initial?.active ?? true }),
    { comparable: toPersona, scope, busy: locked },
  )

  function toggleFocus(value: Focus) {
    edit({ focus: values.focus.includes(value) ? values.focus.filter((f) => f !== value) : [...values.focus, value] })
  }

  return (
    <form {...form} className="stack entity-form">
      <div className="row">
        <label className="grow">
          {t('betaReaders.field.name')}
          <input value={values.name} onChange={(e) => edit({ name: e.target.value })} maxLength={100} required />
        </label>
        <label>
          {t('betaReaders.field.ageGroup')}
          <input value={values.age_group} onChange={(e) => edit({ age_group: e.target.value })} maxLength={100} />
        </label>
        <label>
          {t('betaReaders.field.patience')}
          <select value={values.patience} onChange={(e) => edit({ patience: e.target.value as Patience })}>
            {PATIENCE_VALUES.map((v) => (
              <option key={v} value={v}>
                {t(`betaReaders.patience.${v}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        {t('betaReaders.field.portrait')}
        <textarea rows={2} value={values.portrait} onChange={(e) => edit({ portrait: e.target.value })} maxLength={1500} />
      </label>
      <label>
        {t('betaReaders.field.readingHabits')}
        <textarea rows={2} value={values.reading_habits} onChange={(e) => edit({ reading_habits: e.target.value })} maxLength={800} />
      </label>
      <label>
        {t('betaReaders.field.genreExpectations')}
        <textarea
          rows={2}
          value={values.genre_expectations}
          onChange={(e) => edit({ genre_expectations: e.target.value })}
          maxLength={1500}
        />
      </label>
      <fieldset className="beta-focus">
        <legend>{t('betaReaders.field.focus')}</legend>
        {FOCUS_VALUES.map((v) => (
          <label key={v} className="check">
            <input type="checkbox" checked={values.focus.includes(v)} onChange={() => toggleFocus(v)} />
            {t(`betaReaders.focus.${v}`)}
          </label>
        ))}
      </fieldset>
      <label>
        {t('betaReaders.field.petPeeves')}
        <textarea rows={3} value={values.peeves} onChange={(e) => edit({ peeves: e.target.value })} />
      </label>
      <div className="row">
        <button type="submit" disabled={busy || !values.name.trim()}>
          {t('betaReaders.save')}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('betaReaders.cancel')}
        </button>
      </div>
    </form>
  )
}
