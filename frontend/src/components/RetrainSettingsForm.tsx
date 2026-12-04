import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { BookLanguage, StyleFamily as Genre } from '../api'
import { retrainApi, type RetrainSettings } from '../retrainApi'
import { ErrorMessage } from './ErrorMessage'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'

type Props = { language: BookLanguage; genre: Genre }
type Mode = 'off' | 'propose' | 'automatic'
type NumberKey = 'idle_minutes' | 'min_new_words' | 'min_new_corrections' | 'min_days' | 'cost_cap_usd'

const NUMBERS: { key: NumberKey; step: number }[] = [
  { key: 'min_new_words', step: 1000 },
  { key: 'min_new_corrections', step: 10 },
  { key: 'min_days', step: 1 },
  { key: 'idle_minutes', step: 5 },
  { key: 'cost_cap_usd', step: 0.5 },
]

/** Mode, time window, thresholds and cost cap of automatic retraining, plus new data vs. threshold (M22). */
export default function RetrainSettingsForm({ language, genre }: Props) {
  const { t, i18n } = useTranslation()
  const fmt = useFormat()
  const settings = useApiData(() => retrainApi.settings(), [])
  const rec = useApiData(() => retrainApi.recommendation(language, genre), [language, genre])
  const [edited, setForm] = useState<RetrainSettings | null>(null)
  const form = edited ?? settings.data
  const { run, busy, error: actionError } = useAction()
  const [saved, setSaved] = useState(false)
  const error = [actionError, settings.error, rec.error]
  const key = `${language}-${genre}`

  async function save() {
    if (!form) return
    const result = await run(() => retrainApi.saveSettings(form))
    if (!result) return
    setForm(result)
    setSaved(true)
    await rec.reload()
  }

  const change = (update: Partial<RetrainSettings>) => {
    setSaved(false)
    if (form) setForm({ ...form, ...update })
  }
  const r = rec.data

  return (
    <div className="stack">
      <ErrorMessage error={error} />
      {r && (
        <p className="muted">
          {t('retrain.settings.newData', {
            words: fmt.number(r.new_words),
            wordsThreshold: fmt.number(r.words_threshold),
            corrections: fmt.number(r.new_corrections),
            correctionsThreshold: fmt.number(r.corrections_threshold),
          })}{' '}
          {t(`retrain.settings.reason.${r.reason}`, {
            date: r.next_possible_at ? new Date(r.next_possible_at).toLocaleDateString(i18n.language) : '',
          })}
        </p>
      )}
      {form && (
        <details>
          <summary>{t('retrain.settings.heading')}</summary>
          <div className="stack">
            <label>
              {t('retrain.settings.mode')}
              <select
                value={form.modes?.[key] ?? 'propose'}
                onChange={(e) => change({ modes: { ...form.modes, [key]: e.target.value as Mode } })}
              >
                {(['off', 'propose', 'automatic'] as const).map((m) => (
                  <option key={m} value={m}>
                    {t(`retrain.settings.modes.${m}`)}
                  </option>
                ))}
              </select>
            </label>
            <p className="muted">{t('retrain.settings.modeHint')}</p>
            <div className="row">
              <label>
                {t('retrain.settings.windowStart')}
                <input type="time" value={form.window_start} onChange={(e) => change({ window_start: e.target.value })} />
              </label>
              <label>
                {t('retrain.settings.windowEnd')}
                <input type="time" value={form.window_end} onChange={(e) => change({ window_end: e.target.value })} />
              </label>
              <label>
                {t('retrain.settings.share')}
                <input
                  type="number"
                  min={0}
                  step={5}
                  value={Math.round((form.min_new_share ?? 0) * 100)}
                  onChange={(e) => change({ min_new_share: Number(e.target.value) / 100 })}
                />
              </label>
            </div>
            <div className="row">
              {NUMBERS.map(({ key: k, step }) => (
                <label key={k}>
                  {t(`retrain.settings.${k}`)}
                  <input
                    type="number"
                    min={0}
                    step={step}
                    value={form[k] ?? 0}
                    onChange={(e) => change({ [k]: Number(e.target.value) })}
                  />
                </label>
              ))}
            </div>
            <div className="row">
              <button className="secondary" disabled={busy} onClick={() => void save()}>
                {t('retrain.settings.save')}
              </button>
              {saved && <span className="muted">{t('retrain.settings.saved')}</span>}
            </div>
          </div>
        </details>
      )}
    </div>
  )
}
