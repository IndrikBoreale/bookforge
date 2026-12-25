import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import type { CostEstimate } from '../costsApi'
import { betaReadersApi, isBetaRunning, MODELS, SCOPES, type BetaJob, type BetaModel, type BetaScope } from '../betaReadersApi'
import { useApiData } from '../useApi'
import { useJob } from '../useJob'
import { ErrorMessage } from './ErrorMessage'
import JobProgress from './ui/JobProgress'
import { useErrorText } from './useErrorText'
import { useBudgetConfirm, useMoney } from './useCosts'
import { useFormat } from '../useFormat'
import InfoTip from './ui/InfoTip'

const POLL_MS = 5000

type Settings = { scope: BetaScope; model: BetaModel; sample: number }

/** Start area of a beta reading run (M21): model, scope, cost estimate and progress.
 * `readers` (the number of active personas) reloads the estimate, which needs at least one. */
export default function BetaRunPanel({ slug, readers, onFinished }: { slug: string; readers: number; onFinished: () => void }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = useMoney()
  const errorText = useErrorText()
  const [settings, setSettings] = useState<Settings>({ scope: 'all', model: 'sonnet', sample: 3 })
  const confirmBudget = useBudgetConfirm()
  const { job, setJob, running, start, busy, error } = useJob({
    load: () => betaReadersApi.runStatus(slug),
    deps: [slug],
    isRunning: isBetaRunning,
    ms: POLL_MS,
    onFinished,
    confirm: (): boolean => !estimate.data || confirmBudget(estimate.data),
  })
  const estimate = useApiData(
    () => betaReadersApi.estimateRun(slug, settings),
    [slug, settings.scope, settings.model, settings.sample, running, readers],
  )

  const set = (patch: Partial<Settings>) => setSettings({ ...settings, ...patch })
  const e = estimate.data

  return (
    <div className="stack beta-run">
      <h3>
        {t('betaReaders.run.heading')} <InfoTip text={t('betaReaders.run.tip')} />
      </h3>
      <div className="row beta-run-settings">
        <label>
          {t('betaReaders.run.model')}
          <select value={settings.model} disabled={running} onChange={(ev) => set({ model: ev.target.value as BetaModel })}>
            {MODELS.map((m) => (
              <option key={m} value={m}>
                {t(`betaReaders.model.${m}`)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('betaReaders.run.scope')}
          <select value={settings.scope} disabled={running} onChange={(ev) => set({ scope: ev.target.value as BetaScope })}>
            {SCOPES.map((s) => (
              <option key={s} value={s}>
                {t(`betaReaders.scope.${s}`)}
              </option>
            ))}
          </select>
        </label>
        {settings.scope === 'sample' && (
          <label>
            {t('betaReaders.run.sample')}
            <input
              type="number"
              min={1}
              max={500}
              value={settings.sample}
              disabled={running}
              onChange={(ev) => set({ sample: Math.max(1, Number(ev.target.value) || 1) })}
            />
          </label>
        )}
      </div>
      <p className="muted">{t(`betaReaders.scopeHint.${settings.scope}`)}</p>
      {!running && e && (
        <p className="muted cost-estimate">
          {t('costs.estimate', {
            cost: money(e.cost_usd),
            input: fmt.number(e.input_tokens),
            output: fmt.number(e.output_tokens),
            batch: t('costs.estimateBatch'),
          })}
          {e.exceeds_budget && (
            <>
              {' '}
              <strong className="warning-text">
                {t('costs.estimateExceeds', { spent: money(e.budget.spent_usd), limit: money(e.budget.limit_usd ?? 0) })}
              </strong>
            </>
          )}
        </p>
      )}
      {!running && !e && estimate.error != null && <p className="hint">{errorText(estimate.error)}</p>}
      <div className="row">
        <button type="button" disabled={busy || running || !e} onClick={() => void start(() => betaReadersApi.startRun(slug, settings), setJob)}>
          {running ? t('betaReaders.run.running') : t('betaReaders.run.start')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {job && <BetaJobStatus job={job} budget={e?.budget} />}
    </div>
  )
}

/** `budget` completes the text of a report that failed because the budget is used up. */
function BetaJobStatus({ job, budget }: { job: BetaJob; budget?: CostEstimate['budget'] }) {
  const { t } = useTranslation()
  const states = Object.values(job.states)
  const count = (state: string) => states.filter((s) => s === state).length
  const { report, ...parts } = job.errors
  const failed = Object.keys(parts)
  return (
    <div className="beta-progress">
      <p>
        <strong>{t(`betaReaders.status.${job.status}`)}</strong>
        {job.status === 'in_progress' && ` · ${t(`betaReaders.phase.${job.phase}`)}`}
        {' · '}
        {t('betaReaders.run.chapters', { n: job.chapters.length })}
        {count('done') > 0 && ` · ${t('betaReaders.run.read', { n: count('done') })}`}
        {count('reused') > 0 && ` · ${t('betaReaders.run.reused', { n: count('reused') })}`}
        {job.counts.processing ? ` · ${t('betaReaders.run.processing', { n: job.counts.processing })}` : ''}
      </p>
      {/* M27: the shared job display; requests of the current phase as the bar */}
      <JobProgress
        running={job.status === 'in_progress'}
        startedAt={job.created_at}
        done={(job.counts.succeeded ?? 0) + (job.counts.errored ?? 0)}
        total={Object.values(job.counts).reduce((a, b) => a + b, 0)}
        // The steps of a run that is over are all ticked, which is wrong for a failed one
        steps={job.status === 'failed' ? undefined : PHASES.map((phase) => ({ key: phase, label: t(`betaReaders.phase.${phase}`) }))}
        current={job.phase === 'done' ? 'report' : job.phase}
      />
      {failed.length > 0 && (
        <p className="muted">{t('betaReaders.run.failed', { list: failed.join(', ') })}</p>
      )}
      <ErrorMessage error={report && new ApiError(report, { spent: budget?.spent_usd, limit: budget?.limit_usd })} />
    </div>
  )
}

const PHASES = ['recaps', 'reactions', 'report'] as const
