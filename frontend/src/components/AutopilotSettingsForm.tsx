import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { autopilotApi, type AutopilotSettings } from '../autopilotApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'

type NumberKey = {
  [K in keyof AutopilotSettings]: AutopilotSettings[K] extends number ? K : never
}[keyof AutopilotSettings]
type BoolKey = {
  [K in keyof AutopilotSettings]: AutopilotSettings[K] extends boolean ? K : never
}[keyof AutopilotSettings]

const GATES: { enabled: BoolKey; limits: { key: NumberKey; step: number }[] }[] = [
  { enabled: 'language_enabled', limits: [{ key: 'language_max_per_1000', step: 0.5 }] },
  { enabled: 'typography_enabled', limits: [{ key: 'typography_max', step: 1 }] },
  { enabled: 'sentence_length_enabled', limits: [{ key: 'sentence_length_max', step: 1 }] },
  {
    enabled: 'craft_enabled',
    limits: [
      { key: 'craft_max_high', step: 1 },
      { key: 'craft_max_medium', step: 1 },
    ],
  },
  { enabled: 'continuity_enabled', limits: [{ key: 'continuity_max', step: 1 }] },
  { enabled: 'outline_enabled', limits: [{ key: 'outline_max', step: 1 }] },
  {
    enabled: 'style_enabled',
    limits: [
      { key: 'style_min_score', step: 5 },
      { key: 'style_max_low_share', step: 0.05 },
    ],
  },
]
const LIMITS: { key: NumberKey; step: number }[] = [
  { key: 'max_iterations', step: 1 },
  { key: 'max_passages', step: 1 },
  { key: 'max_cost_usd', step: 0.5 },
]
const OPTIONS: BoolKey[] = ['final_review', 'local_style_rewrite']

/** Scope of the settings (`useLoss`): they stay while Claude writes and go with the approval. */
export const AUTOPILOT = 'autopilot'

export default function SettingsForm({ slug, disabled, onSaved }: { slug: string; disabled: boolean; onSaved: () => void }) {
  const { t } = useTranslation()
  const { data: stored, setData, error } = useApiData(() => autopilotApi.getAutopilotSettings(slug), [slug])
  const save = useAction()
  const [saved, setSaved] = useState(false)
  const form = useEdits(stored ?? ({} as AutopilotSettings))
  const data = form.values

  async function store() {
    setData(await autopilotApi.saveAutopilotSettings(slug, data))
    form.stored(data)
    setSaved(true)
    onSaved()
  }

  useUnsavedInput({ dirty: form.dirty, busy: disabled || save.busy, onSave: () => save.attempt(store), onDiscard: form.discard, temporary: true, scope: AUTOPILOT })

  if (!stored) return <ErrorMessage error={error} />

  const change = (patch: Partial<AutopilotSettings>) => {
    setSaved(false)
    form.edit(patch)
  }
  const setNumber = (key: NumberKey, value: string) => change({ [key]: Number(value) })
  const setBool = (key: BoolKey, value: boolean) => change({ [key]: value })

  return (
    <div className="stack">
      <p className="muted">{t('autopilot.settings.gatesIntro')}</p>
      {GATES.map((gate) => (
        <div key={gate.enabled} className="row">
          <label className="inline">
            <input type="checkbox" checked={data[gate.enabled]} disabled={disabled} onChange={(e) => setBool(gate.enabled, e.target.checked)} />
            {t(`autopilot.settings.${gate.enabled}`)}
          </label>
          {gate.limits.map((limit) => (
            <label key={limit.key}>
              {t(`autopilot.settings.${limit.key}`)}{' '}
              <input
                type="number"
                min={0}
                step={limit.step}
                value={data[limit.key]}
                disabled={disabled || !data[gate.enabled]}
                onChange={(e) => setNumber(limit.key, e.target.value)}
              />
            </label>
          ))}
        </div>
      ))}
      <div className="row">
        {LIMITS.map((limit) => (
          <label key={limit.key}>
            {t(`autopilot.settings.${limit.key}`)}{' '}
            <input type="number" min={0} step={limit.step} value={data[limit.key]} disabled={disabled} onChange={(e) => setNumber(limit.key, e.target.value)} />
          </label>
        ))}
      </div>
      <div className="row">
        <label>
          {t('autopilot.settings.review_model')}{' '}
          <input value={data.review_model} placeholder={t('autopilot.settings.defaultModel')} disabled={disabled} onChange={(e) => change({ review_model: e.target.value })} />
        </label>
        <label>
          {t('autopilot.settings.verify_model')}{' '}
          <input value={data.verify_model} placeholder={t('autopilot.settings.defaultModel')} disabled={disabled} onChange={(e) => change({ verify_model: e.target.value })} />
        </label>
      </div>
      {OPTIONS.map((key) => (
        <label key={key} className="inline">
          <input type="checkbox" checked={data[key]} disabled={disabled} onChange={(e) => setBool(key, e.target.checked)} />
          {t(`autopilot.settings.${key}`)}
        </label>
      ))}
      <div className="row">
        <button className="small secondary" disabled={disabled || save.busy} onClick={() => void save.run(store)}>
          {t('autopilot.settings.save')}
        </button>
        {saved && <span className="good">{t('autopilot.settings.saved')}</span>}
      </div>
      <ErrorMessage error={save.error} />
    </div>
  )
}
