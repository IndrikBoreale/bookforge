import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import {
  costsApi,
  EFFORTS,
  type AiSettings,
  type Preset,
  type Pricing,
  type ProfileChange,
  type ProfileSetting,
} from '../costsApi'
import { useAction, useApiData } from '../useApi'
import { changes, useEdits } from '../useEdits'
import { ask } from '../useLoss'
import { useUnsavedInput } from '../useUnsavedInput'
import AiPresets from './AiPresets'
import { ErrorMessage } from './ErrorMessage'
import { useProfileLabel } from './useCosts'
import { useErrorText } from './useErrorText'
import Collapsible from './ui/Collapsible'
import '../styles/costs.css'
import Intro from './ui/Intro'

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
  const { run, attempt, busy: saving, error } = useAction()
  // Its own, so its error shows at the preset buttons
  const presets = useAction()
  const busy = saving || presets.busy
  const errorText = useErrorText()
  const [saved, setSaved] = useState(false)
  const table = useRef<HTMLTableElement>(null)
  // A refusal stands until the author changes the row it is about
  const [dismissed, setDismissed] = useState<unknown>(null)
  const shown = error === dismissed ? null : error
  const refused = shown instanceof ApiError ? shown : null
  const badRow = refused?.params.profile as string | undefined
  // The message stands next to the button, so focus goes to the field it is about
  useEffect(() => {
    if (!badRow) return
    const row = table.current?.querySelector(`[data-profile="${CSS.escape(badRow)}"]`)
    // Not `includes`: "model without effort" is about the model
    const field = refused?.code.startsWith('costs.ai_effort') ? 'select' : 'input, select'
    row?.querySelector<HTMLElement>(field)?.focus()
  }, [refused, badRow])

  /** An error with its effort named as in the menu. */
  function describe(code: string, params: Record<string, unknown>) {
    const effort = params.effort ? { effort: t(`costs.efforts.${params.effort as string}`) } : {}
    return new ApiError(code, { ...params, ...effort })
  }

  /** Sends a change. The server refuses one that would drop an ignored part of the file: then the
   * author is asked, and a "no" leaves the refusal as the answer. */
  async function send(change: (replaceOwn: boolean) => Promise<AiSettings>, question: string) {
    try {
      return await change(false)
    } catch (refusal) {
      if (!(refusal instanceof ApiError && refusal.code === 'costs.ai_own_settings')) throw refusal
      // Maybe changed since this page was loaded: show that and ask
      setData(await costsApi.aiProfiles())
      if (!ask(question)) throw refusal
      return change(true)
    }
  }

  // Only what was changed here is sent, so another page's changes stay
  async function store() {
    setSaved(false)
    const sent = form.values
    const edited = changes(sent, toValues(rows))
    const profiles: Record<string, ProfileChange> = {}
    for (const r of rows) {
      const change: ProfileChange = {}
      const model = edited[modelKey(r.profile)]
      const effort = edited[effortKey(r.profile)]
      if (model !== undefined) change.model = model.trim() || null
      if (effort !== undefined) change.effort = (effort || null) as ProfileChange['effort']
      if (Object.keys(change).length > 0) profiles[r.profile] = change
    }
    setData(await send((own) => costsApi.saveAiProfiles(profiles, own), t('costs.aiIgnoredConfirm')))
    form.stored(sent)
    setSaved(true)
  }

  /** A change makes "saved" and the refusal of this row old news. */
  function touched(name: string) {
    setSaved(false)
    if (name === badRow) setDismissed(error)
  }

  async function reset(name: string) {
    touched(name)
    setData(await send((own) => costsApi.resetAiProfile(name, own), t('costs.aiIgnoredConfirm')))
    form.discard(modelKey(name), effortKey(name))
  }

  async function resetAll() {
    setSaved(false)
    setData(await send((own) => costsApi.resetAiProfiles(own), t('costs.aiIgnoredConfirm')))
    form.discard()
  }

  // Replaces all settings, so it asks first about what would be lost
  async function choose(preset: Preset) {
    const own = data?.preset === null
    if (!ask(own ? t('costs.presetConfirm') : '', form.dirty ? t('leave.replacesAiInput') : '')) return
    setSaved(false)
    setDismissed(error)
    let result
    try {
      result = await costsApi.chooseAiPreset(preset, own)
    } catch (refusal) {
      if (!(refusal instanceof ApiError && refusal.code === 'costs.ai_own_settings')) throw refusal
      // Changed elsewhere since this page was loaded: show that and ask
      setData(await costsApi.aiProfiles())
      if (!ask(t('costs.presetConfirm'))) return
      result = await costsApi.chooseAiPreset(preset, true)
    }
    setData(result)
    form.discard()
  }

  useUnsavedInput({ dirty: form.dirty, busy, onSave: () => attempt(store), onDiscard: () => form.discard() })

  const changed = (r: ProfileSetting) => !!(r.override.model || r.override.effort || r.override.role)

  return (
    <Collapsible id="costs.ai" title={t('costs.advanced')} unsaved={form.dirty} reasons={[!!error, !!presets.error]}>
      <Intro textKey="costs.advancedIntro" />
      <ErrorMessage error={loadError} />
      {data && (
        <AiPresets
          active={data.preset}
          busy={busy}
          error={presets.error}
          onChoose={(preset) => void presets.run(() => choose(preset))}
        />
      )}
      {data?.ignored && <p className="hint warn">{t('costs.aiIgnored')}</p>}
      <datalist id="ai-models">
        {data?.models.map((m) => (
          <option key={m} value={m} />
        ))}
      </datalist>
      <div className="table-wrap">
        <table className="table ai-table" ref={table}>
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
                  <tr key={r.profile} data-profile={r.profile} className={badRow === r.profile ? 'ai-bad' : undefined}>
                    <td>
                      {name}
                      <span className="muted ai-note">
                        {t('costs.aiDefaultValue', {
                          model: r.shipped_model ?? t('costs.aiPerRun'),
                          effort: shippedEffort,
                        })}
                      </span>
                      {r.model !== r.shipped_model && (
                        <span className="ai-note">
                          {t('costs.aiInForce', { model: r.model, effort: t(`costs.efforts.${r.effort}`) })}
                        </span>
                      )}
                      {r.spreads && <span className="muted ai-note">{t('costs.aiSpreads')}</span>}
                      {/* Also here: focus is on this row, far from the button */}
                      {refused && badRow === r.profile && (
                        <span className="warning-text ai-note">{errorText(describe(refused.code, refused.params))}</span>
                      )}
                      {r.problem && (
                        <span className="warning-text ai-note">
                          {errorText(describe(r.problem.code, r.problem.params))}
                        </span>
                      )}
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
                          aria-invalid={badRow === r.profile || undefined}
                          onChange={(e) => {
                            touched(r.profile)
                            form.edit({ [modelKey(r.profile)]: e.target.value })
                          }}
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
                        aria-invalid={badRow === r.profile || undefined}
                        onChange={(e) => {
                          touched(r.profile)
                          form.edit({ [effortKey(r.profile)]: e.target.value })
                        }}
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
          disabled={busy || !(data?.ignored || rows.some(changed))}
          onClick={() => void run(resetAll)}
        >
          {t('costs.aiResetAll')}
        </button>
        {saved && !form.dirty && (
          <span className="muted" role="status">
            {t('common.saved')}
          </span>
        )}
      </div>
      <ErrorMessage error={refused ? describe(refused.code, refused.params) : shown} />
    </Collapsible>
  )
}
