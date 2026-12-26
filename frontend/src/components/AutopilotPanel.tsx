import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Settings } from 'lucide-react'
import { ApiError } from '../api'
import { autopilotApi, isAutopilotRunning } from '../autopilotApi'
import { useApiData } from '../useApi'
import { useJob } from '../useJob'
import { ask, useLoss } from '../useLoss'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { useMoney } from './useCosts'
import SettingsForm from './AutopilotSettingsForm'
import { QUESTIONS } from './ClarifyQuestion'
import RoundView from './AutopilotRoundView'
import ResultDiff from './AutopilotResultDiff'
import AutopilotTimeline from './AutopilotTimeline'
import AutopilotGateChart from './AutopilotGateChart'
import type { ChapterCtx } from './chapterContext'
import AutopilotRoundDiff from './AutopilotRoundDiff'
import Popover from './ui/Popover'
import '../styles/autopilot.css'

type Props = {
  slug: string
  number: number
  hasDraft: boolean
  /** Number of versions of the text: a new one changes the estimate. */
  versions: number
  // Saves unsaved editor text and notes first, so the autopilot starts from what the author sees.
  ensureSaved: () => Promise<unknown>
  // Locks the text while the run starts; afterwards onRunningChange does.
  track: ChapterCtx['track']
  onRunningChange: (running: boolean) => void
  // Called when a run ends, so the chapter view reloads the new text and versions.
  onFinished: () => void
  onShow: (offset: number, length: number) => void
}

const POLL_MS = 2000

export default function AutopilotPanel({ slug, number, hasDraft, versions, ensureSaved, track, onRunningChange, onFinished, onShow }: Props) {
  const { t } = useTranslation()
  const money = useMoney()
  const errorText = useErrorText()
  const loss = useLoss()
  const estimate = useApiData(() => autopilotApi.estimateAutopilot(slug, number), [slug, number, versions])
  const state = useJob({
    load: () => autopilotApi.getAutopilot(slug, number),
    deps: [slug, number],
    isRunning: (s) => isAutopilotRunning(s.run),
    ms: POLL_MS,
    onFinished,
    confirm: () => {
      const e = estimate.data
      // The first text ends Claude's questions, as a draft of its own does
      const lost = loss('replacesAnswer', QUESTIONS)
      if (!e) return ask(lost)
      const question = t('autopilot.confirmStart', { typical: money(e.typical_usd), max: money(e.max_usd) })
      return ask(question, e.exceeds_budget ? t('autopilot.exceedsBudget') : '', lost)
    },
  })
  const run = state.job?.run ?? null
  const running = state.running
  // M27: round picked in the timeline; its diff and gate values are highlighted
  const [selected, setSelected] = useState<number | null>(null)
  const selectedRound = run?.rounds.find((r) => r.index === selected) ?? null
  useEffect(() => onRunningChange(running), [running, onRunningChange])

  async function start() {
    // The job is set inside `track`, so no gap opens before onRunningChange locks the text
    await track(
      () =>
        state.start(
          async () => {
            await ensureSaved()
            return autopilotApi.startAutopilot(slug, number)
          },
          (started) => state.setJob({ run: started }),
        ),
      true,
    )
  }

  async function cancel() {
    const result = await state.run(() => autopilotApi.cancelAutopilot(slug, number))
    if (result) state.setJob(result)
  }

  const e = estimate.data
  return (
    <div className="stack">
      <div className="row spread autopilot-intro">
        <p className="muted">{t('autopilot.intro')}</p>
        <Popover label={t('autopilot.settings.heading')} icon={<Settings size={15} aria-hidden />}>
          <SettingsForm slug={slug} disabled={running} onSaved={() => void estimate.reload()} />
        </Popover>
      </div>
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
          <button className="danger" disabled={state.busy} onClick={() => void cancel()}>
            {t('autopilot.cancel')}
          </button>
        ) : (
          <button disabled={state.busy || state.loading} onClick={() => void start()}>
            {hasDraft ? t('autopilot.startRevise') : t('autopilot.startDraft')}
          </button>
        )}
      </div>
      <ErrorMessage error={state.error} />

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
          <AutopilotTimeline run={run} selected={selected} onSelect={(i) => setSelected((s) => (s === i ? null : i))} />
          <AutopilotGateChart rounds={run.rounds} selected={selected} />
          {selectedRound && <AutopilotRoundDiff slug={slug} number={number} round={selectedRound} />}
          {run.rounds.map((round, i) => (
            <RoundView key={round.index} round={round} last={!running && i === run.rounds.length - 1} onShow={onShow} />
          ))}
          {!running && <ResultDiff slug={slug} number={number} run={run} />}
        </div>
      )}
    </div>
  )
}
