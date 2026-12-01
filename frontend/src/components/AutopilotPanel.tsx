import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import { autopilotApi, type AutopilotRound, type AutopilotRun, type AutopilotSettings } from '../autopilotApi'
import { chaptersApi, type DiffResult } from '../chaptersApi'
import { useAction, useApiData } from '../useApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { useMoney } from './useCosts'

type Props = {
  slug: string
  number: number
  hasDraft: boolean
  // Saves unsaved editor text and notes first, so the autopilot starts from what the author sees.
  ensureSaved: () => Promise<unknown>
  onRunningChange: (running: boolean) => void
  // Called when a run ends, so the chapter view reloads the new text and versions.
  onFinished: () => void
  onShow: (offset: number, length: number) => void
}

const POLL_MS = 2000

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

function SettingsForm({ slug, disabled, onSaved }: { slug: string; disabled: boolean; onSaved: () => void }) {
  const { t } = useTranslation()
  const { data, setData, error } = useApiData(() => autopilotApi.getAutopilotSettings(slug), [slug])
  const save = useAction()
  const [saved, setSaved] = useState(false)
  if (!data) return <ErrorMessage error={error} />

  const setNumber = (key: NumberKey, value: string) => {
    setSaved(false)
    setData({ ...data, [key]: Number(value) })
  }
  const setBool = (key: BoolKey, value: boolean) => {
    setSaved(false)
    setData({ ...data, [key]: value })
  }

  async function submit() {
    const result = await save.run(() => autopilotApi.saveAutopilotSettings(slug, data!))
    if (result) {
      setData(result)
      setSaved(true)
      onSaved()
    }
  }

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
          <input value={data.review_model} placeholder={t('autopilot.settings.defaultModel')} disabled={disabled} onChange={(e) => { setSaved(false); setData({ ...data, review_model: e.target.value }) }} />
        </label>
        <label>
          {t('autopilot.settings.verify_model')}{' '}
          <input value={data.verify_model} placeholder={t('autopilot.settings.defaultModel')} disabled={disabled} onChange={(e) => { setSaved(false); setData({ ...data, verify_model: e.target.value }) }} />
        </label>
      </div>
      {OPTIONS.map((key) => (
        <label key={key} className="inline">
          <input type="checkbox" checked={data[key]} disabled={disabled} onChange={(e) => setBool(key, e.target.checked)} />
          {t(`autopilot.settings.${key}`)}
        </label>
      ))}
      <div className="row">
        <button className="small secondary" disabled={disabled || save.busy} onClick={() => void submit()}>
          {t('autopilot.settings.save')}
        </button>
        {saved && <span className="good">{t('autopilot.settings.saved')}</span>}
      </div>
      <ErrorMessage error={save.error} />
    </div>
  )
}

function RoundView({ round, last, onShow }: { round: AutopilotRound; last: boolean; onShow: (offset: number, length: number) => void }) {
  const { t } = useTranslation()
  const money = useMoney()
  return (
    <details className="diff-details" open={last}>
      <summary>
        {t('autopilot.round', { n: round.index })} · {t('autopilot.penalty', { value: round.penalty })} · {money(round.cost_usd)}
      </summary>
      <table className="autopilot-gates">
        <thead>
          <tr>
            <th>{t('autopilot.gate')}</th>
            <th>{t('autopilot.value')}</th>
            <th>{t('autopilot.limit')}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {round.gates.map((g) => (
            <tr key={g.key}>
              <td>{t(`autopilot.gates.${g.key}`)}</td>
              <td>{g.skipped ? '–' : g.value}</td>
              <td>{g.limit}</td>
              <td className={g.skipped ? 'muted' : g.passed ? 'good' : 'bad'}>
                {g.skipped ? t('autopilot.skipped') : g.passed ? '✓' : '✗'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {round.findings.length > 0 && (
        <>
          <h4>{t('autopilot.findings')}</h4>
          <ul className="issue-list">
            {round.findings.map((f, i) => (
              <li key={i}>
                <span className="badge">{t(`autopilot.source.${f.source}`)} · {t(`autopilot.severity.${f.severity}`)}</span>{' '}
                {f.comment}
                {last && f.offset !== null && f.offset !== undefined && (
                  <>
                    {' '}
                    <button className="small secondary" onClick={() => onShow(f.offset!, f.length)}>
                      {t('autopilot.show')}
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {round.open_notes.length > 0 && (
        <>
          <h4>{t('autopilot.openNotes')}</h4>
          <ul>
            {round.open_notes.map((note, i) => (
              <li key={i}>{note}</li>
            ))}
          </ul>
        </>
      )}
      {round.changes.length > 0 && (
        <>
          <h4>{t('autopilot.changes', { n: round.changes.length })}</h4>
          <ul className="issue-list">
            {round.changes.map((c, i) => (
              <li key={i} className="stack">
                <span className="muted">
                  {t(`autopilot.by.${c.by}`)}: {c.reasons.map((r) => (r === 'typography' ? t('autopilot.typographyFix') : r)).join(' · ')}
                </span>
                <span>
                  <del>{c.before}</del> <ins>{c.after}</ins>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  )
}

function ResultDiff({ slug, number, run }: { slug: string; number: number; run: AutopilotRun }) {
  const { t } = useTranslation()
  const [diff, setDiff] = useState<DiffResult | null>(null)
  const action = useAction()
  const from = run.start_version
  const to = run.end_version
  if (from == null || to == null || from === to) return null

  async function load() {
    const result = await action.run(() => chaptersApi.diffChapter(slug, number, { from_version: from, to_version: to }))
    if (result) setDiff(result)
  }

  return (
    <div className="stack">
      {!diff && (
        <button className="small secondary" disabled={action.busy} onClick={() => void load()}>
          {t('autopilot.showDiff', { from, to })}
        </button>
      )}
      {diff && (
        <>
          <p className="muted">{t('diff.stats', { added: diff.added_words, removed: diff.removed_words })}</p>
          <DiffText segments={diff.segments} mode="inline" />
        </>
      )}
      <ErrorMessage error={action.error} />
    </div>
  )
}

export default function AutopilotPanel({ slug, number, hasDraft, ensureSaved, onRunningChange, onFinished, onShow }: Props) {
  const { t } = useTranslation()
  const money = useMoney()
  const errorText = useErrorText()
  const state = useApiData(() => autopilotApi.getAutopilot(slug, number), [slug, number])
  const estimate = useApiData(() => autopilotApi.estimateAutopilot(slug, number), [slug, number, hasDraft])
  const action = useAction()
  const run = state.data?.run ?? null
  const running = run?.status === 'running'
  const wasRunning = useRef(false)
  const { reload } = state

  useEffect(() => {
    onRunningChange(running)
    if (wasRunning.current && !running) onFinished()
    wasRunning.current = running
    if (!running) return
    const timer = setInterval(() => void reload(), POLL_MS)
    return () => clearInterval(timer)
  }, [running, reload, onRunningChange, onFinished])

  async function start() {
    const e = estimate.data
    if (e) {
      const question = t('autopilot.confirmStart', { typical: money(e.typical_usd), max: money(e.max_usd) })
      if (!confirm(e.exceeds_budget ? `${question}\n\n${t('autopilot.exceedsBudget')}` : question)) return
    }
    const started = await action.run(async () => {
      await ensureSaved()
      return autopilotApi.startAutopilot(slug, number)
    })
    if (started) state.setData({ run: started })
  }

  async function cancel() {
    const result = await action.run(() => autopilotApi.cancelAutopilot(slug, number))
    if (result) state.setData(result)
  }

  const e = estimate.data
  return (
    <div className="stack">
      <p className="muted">{t('autopilot.intro')}</p>
      {!running && e && (
        <p className="muted cost-estimate">
          {t('autopilot.estimate', { typical: money(e.typical_usd), max: money(e.max_usd) })}
          {e.exceeds_budget && <span className="bad"> {t('autopilot.exceedsBudget')}</span>}
        </p>
      )}
      {!running && estimate.error instanceof ApiError && estimate.error.code === 'autopilot.no_beats' && (
        <p className="hint">{errorText(estimate.error)}</p>
      )}
      <div className="row">
        {running ? (
          <button className="danger" disabled={action.busy} onClick={() => void cancel()}>
            {t('autopilot.cancel')}
          </button>
        ) : (
          <button disabled={action.busy || state.loading} onClick={() => void start()}>
            {hasDraft ? t('autopilot.startRevise') : t('autopilot.startDraft')}
          </button>
        )}
      </div>
      <ErrorMessage error={action.error ?? state.error} />

      {run && (
        <div className="stack">
          {running ? (
            <p className="hint" aria-live="polite">
              {t('autopilot.progress', {
                step: t(`autopilot.step.${run.step}`),
                round: Math.max(1, run.rounds.length),
                max: run.max_iterations + 1,
                cost: money(run.cost_usd),
              })}
            </p>
          ) : (
            <p>
              <strong>{t(`autopilot.stop.${run.stop_reason ?? run.status}`)}</strong>{' '}
              <span className="muted">
                {t('autopilot.summary', { rounds: run.rounds.length, cost: money(run.cost_usd), limit: money(run.max_cost_usd) })}
              </span>
            </p>
          )}
          {run.error && <p className="bad">{errorText(new ApiError(String(run.error.code), (run.error.params ?? {}) as Record<string, unknown>))}</p>}
          {!running && <p className="muted">{t('autopilot.approveHint')}</p>}
          {run.rounds.map((round, i) => (
            <RoundView key={round.index} round={round} last={!running && i === run.rounds.length - 1} onShow={onShow} />
          ))}
          {!running && <ResultDiff slug={slug} number={number} run={run} />}
        </div>
      )}

      <details>
        <summary>{t('autopilot.settings.heading')}</summary>
        <SettingsForm slug={slug} disabled={running} onSaved={() => void estimate.reload()} />
      </details>
    </div>
  )
}
