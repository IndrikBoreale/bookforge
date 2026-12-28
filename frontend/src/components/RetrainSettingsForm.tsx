import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { BookLanguage, StyleFamily as Genre } from '../api'
import { retrainApi, type RetrainSettings } from '../retrainApi'
import { ErrorMessage } from './ErrorMessage'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useFormat } from '../useFormat'
import { useUnsavedInput } from '../useUnsavedInput'
import Intro from './ui/Intro'

type Props = { language: BookLanguage; genre: Genre; /** A run that starts or ends changes what is new. */ runs: number }
type Mode = 'off' | 'propose' | 'automatic'
type NumberKey = 'idle_minutes' | 'min_new_words' | 'min_new_corrections' | 'min_days' | 'cost_cap_usd'

const NUMBERS: { key: NumberKey; step: number }[] = [
  { key: 'min_new_words', step: 1000 },
  { key: 'min_new_corrections', step: 10 },
  { key: 'min_days', step: 1 },
  { key: 'idle_minutes', step: 5 },
  { key: 'cost_cap_usd', step: 0.5 },
]

// A genre without a mode of its own is on "propose"
const comparable = (s: RetrainSettings) => ({
  ...s,
  modes: Object.entries(s.modes ?? {})
    .filter(([, mode]) => mode !== 'propose')
    .sort(),
})

/**
 * Mode, time window, thresholds and cost cap of automatic retraining, plus new data vs. threshold (M22).
 * One set of settings for all languages and genres, only the mode is per pair: the form stays with
 * its input when the author chooses another pair or a run ends.
 */
export default function RetrainSettingsForm({ language, genre, runs }: Props) {
  const { t, i18n } = useTranslation()
  const fmt = useFormat()
  const settings = useApiData(() => retrainApi.settings(), [])
  const rec = useApiData(() => retrainApi.recommendation(language, genre), [language, genre, runs])
  const {
    values: form,
    dirty,
    edit,
    discard,
    stored,
  } = useEdits(settings.data ?? ({} as RetrainSettings), comparable)
  const { run, attempt, busy, error: actionError } = useAction()
  const [saved, setSaved] = useState(false)
  const error = [actionError, settings.error, rec.error]
  const key = `${language}-${genre}`

  async function store() {
    settings.setData(await retrainApi.saveSettings(form))
    stored(form)
    setSaved(true)
    void rec.reload()
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard })

  const change = (update: Partial<RetrainSettings>) => {
    setSaved(false)
    edit(update)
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
      {settings.data && (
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
            <Intro textKey="retrain.settings.modeHint" />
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
              <button className="secondary" disabled={busy} onClick={() => void run(store)}>
                {t('retrain.settings.save')}
              </button>
              {saved && !dirty && <span className="muted">{t('retrain.settings.saved')}</span>}
            </div>
          </div>
        </details>
      )}
    </div>
  )
}
