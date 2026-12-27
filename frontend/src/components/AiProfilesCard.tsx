import { useTranslation } from 'react-i18next'
import { costsApi, EFFORTS, type Pricing, type ProfileOverride, type ProfileSetting } from '../costsApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import { useProfileLabel } from './useCosts'
import Collapsible from './ui/Collapsible'
import '../styles/costs.css'

const modelKey = (name: string) => `model ${name}`
const effortKey = (name: string) => `effort ${name}`
const toValues = (rows: ProfileSetting[]) =>
  Object.fromEntries(
    rows.flatMap((r) => [
      [modelKey(r.profile), r.override.model ?? ''],
      [effortKey(r.profile), r.override.effort ?? ''],
    ]),
  )

/** Model and effort per function, on top of the shipped values. Closed until asked for. */
export default function AiProfilesCard({ pricing }: { pricing?: Pricing | null }) {
  const { t } = useTranslation()
  const label = useProfileLabel()
  // Loaded again with new prices: they change which models are known
  const { data, setData, error: loadError } = useApiData(() => costsApi.aiProfiles(), [pricing])
  const rows = data?.profiles ?? []
  const form = useEdits<Record<string, string>>(toValues(rows))
  const { run, attempt, busy, error } = useAction()

  async function store() {
    const sent = form.values
    const profiles: Record<string, ProfileOverride> = {}
    for (const r of rows) {
      const model = sent[modelKey(r.profile)].trim() || null
      const effort = (sent[effortKey(r.profile)] || null) as ProfileOverride['effort']
      const role = r.override.role ?? null
      if (model || effort || role) profiles[r.profile] = { role, model, effort }
    }
    setData(await costsApi.saveAiProfiles(profiles))
    form.stored(sent)
  }

  async function reset(name: string) {
    setData(await costsApi.resetAiProfile(name))
    form.discard(modelKey(name), effortKey(name))
  }

  async function resetAll() {
    setData(await costsApi.resetAiProfiles())
    form.discard()
  }

  useUnsavedInput({ dirty: form.dirty, busy, onSave: () => attempt(store), onDiscard: () => form.discard() })

  const changed = (r: ProfileSetting) => !!(r.override.model || r.override.effort || r.override.role)

  return (
    <Collapsible id="costs.ai" title={t('costs.advanced')}>
      <p className="muted">{t('costs.advancedIntro')}</p>
      <ErrorMessage error={[error, loadError]} />
      <datalist id="ai-models">
        {data?.models.map((m) => (
          <option key={m} value={m} />
        ))}
      </datalist>
      <div className="table-wrap">
        <table className="table ai-table">
          <thead>
            <tr>
              <th>{t('costs.aiFunction')}</th>
              <th>{t('costs.aiModel')}</th>
              <th>{t('costs.aiEffort')}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {[...rows]
              .sort((a, b) => label(a.profile).localeCompare(label(b.profile)))
              .map((r) => {
                const name = label(r.profile)
                const shippedEffort = t(`costs.efforts.${r.shipped_effort}`)
                return (
                  <tr key={r.profile}>
                    <td>
                      {name}
                      <span className="muted ai-note">
                        {t('costs.aiDefaultValue', {
                          model: r.shipped_model ?? t('costs.aiPerRun'),
                          effort: shippedEffort,
                        })}
                      </span>
                      {r.spreads && <span className="warning-text ai-note">{t('costs.aiSpreads')}</span>}
                    </td>
                    <td>
                      {r.shipped_model === null ? (
                        <span className="muted">{t('costs.aiPerRun')}</span>
                      ) : (
                        <input
                          list="ai-models"
                          value={form.values[modelKey(r.profile)] ?? ''}
                          placeholder={t('costs.aiModelPlaceholder')}
                          aria-label={t('costs.aiModelLabel', { name })}
                          onChange={(e) => form.edit({ [modelKey(r.profile)]: e.target.value })}
                        />
                      )}
                      {!r.known_price && (
                        <span className="warning-text ai-note">{t('costs.aiUnknownPrice', { model: r.model })}</span>
                      )}
                    </td>
                    <td>
                      <select
                        value={form.values[effortKey(r.profile)] ?? ''}
                        aria-label={t('costs.aiEffortLabel', { name })}
                        onChange={(e) => form.edit({ [effortKey(r.profile)]: e.target.value })}
                      >
                        <option value="">{t('costs.aiEffortDefault', { effort: shippedEffort })}</option>
                        {EFFORTS.map((effort) => (
                          <option key={effort} value={effort}>
                            {t(`costs.efforts.${effort}`)}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="secondary small"
                        aria-label={t('costs.aiResetLabel', { name })}
                        disabled={busy || !changed(r)}
                        onClick={() => void run(() => reset(r.profile))}
                      >
                        {t('costs.aiReset')}
                      </button>
                    </td>
                  </tr>
                )
              })}
          </tbody>
        </table>
      </div>
      <div className="row">
        <button type="button" disabled={busy || !form.dirty} onClick={() => void run(store)}>
          {t('common.save')}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy || !rows.some(changed)}
          onClick={() => void run(resetAll)}
        >
          {t('costs.aiResetAll')}
        </button>
      </div>
    </Collapsible>
  )
}
