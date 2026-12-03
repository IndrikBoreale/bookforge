import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  FOCUS_VALUES,
  PATIENCE_VALUES,
  type Focus,
  type Patience,
  type Persona,
  type PersonaCreate,
} from '../betaReadersApi'

type Props = {
  initial?: Persona
  busy: boolean
  onSubmit: (data: PersonaCreate) => void
  onCancel: () => void
}

/** Form for creating or editing a reader persona. */
export default function BetaPersonaForm({ initial, busy, onSubmit, onCancel }: Props) {
  const { t } = useTranslation()
  const [name, setName] = useState(initial?.name ?? '')
  const [ageGroup, setAgeGroup] = useState(initial?.age_group ?? '')
  const [portrait, setPortrait] = useState(initial?.portrait ?? '')
  const [habits, setHabits] = useState(initial?.reading_habits ?? '')
  const [expectations, setExpectations] = useState(initial?.genre_expectations ?? '')
  const [focus, setFocus] = useState<Focus[]>(initial?.focus ?? [])
  const [peeves, setPeeves] = useState((initial?.pet_peeves ?? []).join('\n'))
  const [patience, setPatience] = useState<Patience>(initial?.patience ?? 'medium')

  function toggleFocus(value: Focus) {
    setFocus((current) =>
      current.includes(value) ? current.filter((f) => f !== value) : [...current, value],
    )
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    onSubmit({
      name: name.trim(),
      age_group: ageGroup,
      portrait,
      reading_habits: habits,
      genre_expectations: expectations,
      focus,
      pet_peeves: peeves
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
      patience,
      active: initial?.active ?? true,
    })
  }

  return (
    <form className="stack entity-form" onSubmit={submit}>
      <div className="row">
        <label className="grow">
          {t('betaReaders.field.name')}
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
        </label>
        <label>
          {t('betaReaders.field.ageGroup')}
          <input value={ageGroup} onChange={(e) => setAgeGroup(e.target.value)} maxLength={100} />
        </label>
        <label>
          {t('betaReaders.field.patience')}
          <select value={patience} onChange={(e) => setPatience(e.target.value as Patience)}>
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
        <textarea rows={2} value={portrait} onChange={(e) => setPortrait(e.target.value)} maxLength={1500} />
      </label>
      <label>
        {t('betaReaders.field.readingHabits')}
        <textarea rows={2} value={habits} onChange={(e) => setHabits(e.target.value)} maxLength={800} />
      </label>
      <label>
        {t('betaReaders.field.genreExpectations')}
        <textarea
          rows={2}
          value={expectations}
          onChange={(e) => setExpectations(e.target.value)}
          maxLength={1500}
        />
      </label>
      <fieldset className="beta-focus">
        <legend>{t('betaReaders.field.focus')}</legend>
        {FOCUS_VALUES.map((v) => (
          <label key={v} className="check">
            <input type="checkbox" checked={focus.includes(v)} onChange={() => toggleFocus(v)} />
            {t(`betaReaders.focus.${v}`)}
          </label>
        ))}
      </fieldset>
      <label>
        {t('betaReaders.field.petPeeves')}
        <textarea rows={3} value={peeves} onChange={(e) => setPeeves(e.target.value)} />
      </label>
      <div className="row">
        <button type="submit" disabled={busy || !name.trim()}>
          {t('betaReaders.save')}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('betaReaders.cancel')}
        </button>
      </div>
    </form>
  )
}
