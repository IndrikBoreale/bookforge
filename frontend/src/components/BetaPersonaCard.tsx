import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { betaReadersApi, type Persona, type PersonaCreate } from '../betaReadersApi'
import { useAction } from '../useApi'
import BetaPersonaForm from './BetaPersonaForm'
import { ErrorMessage } from './ErrorMessage'

/** Scope of the edited personas (`useLoss`). */
export const PERSONAS = 'personas'

type Props = {
  slug: string
  persona: Persona
  /** All personas are being replaced. */
  locked: boolean
  onChanged: (persona: Persona) => void
  onDeleted: (id: number) => void
}

/** One reader persona: summary, activate/deactivate, edit and delete. */
export default function BetaPersonaCard({ slug, persona, locked, onChanged, onDeleted }: Props) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const { run, attempt, busy, error } = useAction()

  async function save(data: PersonaCreate) {
    onChanged(await attempt(() => betaReadersApi.updatePersona(slug, persona.id, data)))
    setEditing(false)
  }

  async function toggleActive() {
    const saved = await run(() =>
      betaReadersApi.updatePersona(slug, persona.id, { active: !persona.active }),
    )
    if (saved) onChanged(saved)
  }

  async function remove() {
    if (!confirm(t('betaReaders.confirmDelete', { name: persona.name }))) return
    const done = await run(async () => {
      await betaReadersApi.deletePersona(slug, persona.id)
      return true
    })
    if (done) onDeleted(persona.id)
  }

  if (editing) {
    return (
      <li className="beta-persona">
        <BetaPersonaForm initial={persona} scope={PERSONAS} locked={locked} onSave={save} onCancel={() => setEditing(false)} />
        <ErrorMessage error={error} />
      </li>
    )
  }

  return (
    <li className={persona.active ? 'beta-persona' : 'beta-persona inactive'}>
      <div className="entity-head">
        <strong>{persona.name}</strong>
        {persona.age_group && <span className="muted">{persona.age_group}</span>}
        <span className={`badge patience-${persona.patience}`}>
          {t('betaReaders.patienceBadge', { value: t(`betaReaders.patience.${persona.patience}`) })}
        </span>
        {!persona.active && <span className="badge">{t('betaReaders.inactive')}</span>}
      </div>
      {persona.portrait && <p>{persona.portrait}</p>}
      {persona.reading_habits && (
        <p>
          <span className="muted">{t('betaReaders.field.readingHabits')}: </span>
          {persona.reading_habits}
        </p>
      )}
      {persona.genre_expectations && (
        <p>
          <span className="muted">{t('betaReaders.field.genreExpectations')}: </span>
          {persona.genre_expectations}
        </p>
      )}
      {persona.focus.length > 0 && (
        <p className="beta-tags">
          <span className="muted">{t('betaReaders.field.focus')}: </span>
          {persona.focus.map((f) => (
            <span key={f} className="badge">
              {t(`betaReaders.focus.${f}`)}
            </span>
          ))}
        </p>
      )}
      {persona.pet_peeves.length > 0 && (
        <div>
          <span className="muted">{t('betaReaders.field.petPeeves')}:</span>
          <ul className="beta-peeves">
            {persona.pet_peeves.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="row">
        <button type="button" className="small secondary" onClick={() => setEditing(true)}>
          {t('betaReaders.edit')}
        </button>
        <button type="button" className="small secondary" disabled={busy} onClick={() => void toggleActive()}>
          {persona.active ? t('betaReaders.deactivate') : t('betaReaders.activate')}
        </button>
        <button type="button" className="small secondary" disabled={busy} onClick={() => void remove()}>
          {t('betaReaders.delete')}
        </button>
      </div>
      <ErrorMessage error={error} />
    </li>
  )
}
