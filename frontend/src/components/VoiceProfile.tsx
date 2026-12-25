import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAction } from '../useApi'
import { useEditForm } from '../useEditForm'
import { hasVoice, voicesApi, type Voice } from '../voicesApi'
import { ErrorMessage } from './ErrorMessage'

const TEXTS = ['style', 'address'] as const
const LISTS = ['habits', 'avoid', 'examples'] as const
type Draft = Record<(typeof TEXTS)[number] | (typeof LISTS)[number], string>

// Lists are edited as text, one item per line
const toDraft = (v: Voice): Draft => ({
  style: v.style,
  address: v.address,
  habits: v.habits.join('\n'),
  avoid: v.avoid.join('\n'),
  examples: v.examples.join('\n'),
})

const items = (text: string) =>
  text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)

const toVoice = (d: Draft): Voice => ({
  style: d.style.trim(),
  address: d.address.trim(),
  habits: items(d.habits),
  avoid: items(d.avoid),
  examples: items(d.examples),
})

type Props = {
  slug: string
  /** Bible entry of a character; the ID is negative for an entry of the series Bible */
  entity: { id: number; name: string; voice: Voice }
  /** Missing: the profile is only shown */
  onSave?: (voice: Voice) => Promise<unknown>
}

/** How a character speaks: shown below its Story Bible entry, edited or suggested by Claude. */
export default function VoiceProfile({ slug, entity, onSave }: Props) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const { run, busy: suggesting, error: suggestError, clearError } = useAction()
  const exists = hasVoice(entity.voice)
  const { values, edit, cancel, busy, error, form } = useEditForm(
    toDraft(entity.voice),
    async (draft) => {
      await onSave?.(toVoice(draft))
      setOpen(false)
    },
    { comparable: toVoice, busy: suggesting },
  )

  async function suggest() {
    const voice = await run(() => voicesApi.suggest(slug, entity.id))
    if (!voice) return
    edit(toDraft(voice))
    setOpen(true)
  }

  if (!open)
    return (
      <div className="stack">
        {exists && (
          <p className="small-text">
            <span className="muted">{t('voices.heading')}:</span>{' '}
            {[entity.voice.style, entity.voice.address, ...entity.voice.habits].filter(Boolean).join(' · ')}
          </p>
        )}
        {onSave && (
          <div className="row">
            <button className="small secondary" onClick={() => setOpen(true)}>
              {exists ? t('voices.edit') : t('voices.add')}
            </button>
          </div>
        )}
      </div>
    )

  return (
    // The suggestion replaces all fields: no input meanwhile
    <form
      {...form}
      inert={busy}
      className="stack"
      aria-label={t('voices.formLabel', { name: entity.name })}
    >
      <p className="muted small-text">{t('voices.intro')}</p>
      <div className="row">
        <button type="button" className="small secondary" disabled={suggesting} onClick={() => void suggest()}>
          {suggesting ? t('common.working') : t('voices.suggest')}
        </button>
        <span className="muted small-text">{t('voices.suggestHint')}</span>
      </div>
      {[...TEXTS, ...LISTS].map((key) => (
        <label key={key}>
          {t(`voices.${key}`)}
          <textarea
            rows={key === 'address' ? 1 : 2}
            maxLength={key === 'address' ? 500 : 2000}
            placeholder={t(`voices.placeholder.${key}`)}
            value={values[key]}
            onChange={(e) => edit({ [key]: e.target.value })}
          />
        </label>
      ))}
      <div className="row">
        <button type="submit" className="small" disabled={busy}>
          {t('common.save')}
        </button>
        <button
          type="button"
          className="small secondary"
          onClick={() => {
            setOpen(false)
            cancel()
            clearError()
          }}
        >
          {t('common.cancel')}
        </button>
      </div>
      <ErrorMessage error={[error, suggestError]} />
    </form>
  )
}
