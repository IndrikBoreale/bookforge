import { useTranslation } from 'react-i18next'
import { PRESETS, type Preset } from '../costsApi'
import { ErrorMessage } from './ErrorMessage'

/** The three ready sets of model and effort; `active` is null for the author's own settings. */
export default function AiPresets({
  active,
  busy,
  error,
  onChoose,
}: {
  active: Preset | null
  busy: boolean
  error: unknown
  onChoose: (preset: Preset) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="ai-presets" role="group" aria-labelledby="ai-presets-title">
      <strong id="ai-presets-title">{t('costs.presetTitle')}</strong>
      {PRESETS.map((preset) => (
        <div key={preset} className="ai-preset">
          <button
            type="button"
            className="secondary small"
            aria-pressed={active === preset}
            aria-describedby={`ai-preset-${preset}`}
            // Not `disabled`: that would drop the keyboard focus while the choice is saved
            aria-disabled={busy}
            onClick={() => !busy && onChoose(preset)}
          >
            {t(`costs.presets.${preset}`)}
          </button>
          <span className="muted" id={`ai-preset-${preset}`}>
            {t(`costs.presetHints.${preset}`)}
          </span>
        </div>
      ))}
      {active === null && <p className="ai-own">{t('costs.presetOwn')}</p>}
      <ErrorMessage error={error} />
    </div>
  )
}
