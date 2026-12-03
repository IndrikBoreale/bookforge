import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { betaReadersApi, MODELS, SCOPES, type BetaJob, type BetaModel, type BetaScope } from '../betaReadersApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { useMoney } from './useCosts'

const POLL_MS = 5000

type Settings = { scope: BetaScope; model: BetaModel; sample: number }

/** Start area of a beta reading run (M21): model, scope, cost estimate and progress. */
export default function BetaRunPanel({ slug, onFinished }: { slug: string; onFinished: () => void }) {
  const { t, i18n } = useTranslation()
  const money = useMoney()
  const errorText = useErrorText()
  const [settings, setSettings] = useState<Settings>({ scope: 'all', model: 'sonnet', sample: 3 })
  const { data: job, setData: setJob, error: jobError } = useApiData(() => betaReadersApi.runStatus(slug), [slug])
  const running = job?.status === 'in_progress'
  const estimate = useApiData(
    () => betaReadersApi.estimateRun(slug, settings),
    [slug, settings.scope, settings.model, settings.sample, running],
  )
  const { run, busy, error } = useAction()
  const { run: poll, error: pollError } = useAction()

  useEffect(() => {
    if (!running) return
    const timer = setInterval(async () => {
      const next = await poll(() => betaReadersApi.runStatus(slug))
      if (next === undefined) return
      setJob(next)
      if (next?.status !== 'in_progress') onFinished()
    }, POLL_MS)
    return () => clearInterval(timer)
  }, [running, slug, poll, setJob, onFinished])

  async function start() {
    const e = estimate.data
    if (e?.exceeds_budget && e.budget.state !== 'exceeded') {
      const budget = { spent: money(e.budget.spent_usd), limit: money(e.budget.limit_usd ?? 0) }
      if (!window.confirm(t('costs.estimateConfirm', { cost: money(e.cost_usd), ...budget }))) return
    }
    const started = await run(() => betaReadersApi.startRun(slug, settings))
    if (started) setJob(started)
  }

  const set = (patch: Partial<Settings>) => setSettings({ ...settings, ...patch })
  const num = new Intl.NumberFormat(i18n.language)
  const e = estimate.data

  return (
    <div className="stack beta-run">
      <h3>{t('betaReaders.run.heading')}</h3>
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
            input: num.format(e.input_tokens),
            output: num.format(e.output_tokens),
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
        <button type="button" disabled={busy || running || !e} onClick={() => void start()}>
          {running ? t('betaReaders.run.running') : t('betaReaders.run.start')}
        </button>
      </div>
      <ErrorMessage error={error ?? pollError ?? jobError} />
      {job && <JobProgress job={job} />}
    </div>
  )
}

function JobProgress({ job }: { job: BetaJob }) {
  const { t } = useTranslation()
  const states = Object.values(job.states)
  const count = (state: string) => states.filter((s) => s === state).length
  const failed = Object.entries(job.errors)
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
      <ol className="beta-phases">
        {(['recaps', 'reactions', 'report'] as const).map((phase) => (
          <li key={phase} className={phaseClass(job, phase)}>
            {t(`betaReaders.phase.${phase}`)}
          </li>
        ))}
      </ol>
      {failed.length > 0 && (
        <p className="muted">{t('betaReaders.run.failed', { list: failed.map(([key]) => key).join(', ') })}</p>
      )}
    </div>
  )
}

const ORDER = ['recaps', 'reactions', 'report', 'done']

function phaseClass(job: BetaJob, phase: string) {
  const current = ORDER.indexOf(job.phase)
  const own = ORDER.indexOf(phase)
  if (own < current) return 'done'
  return own === current && job.status === 'in_progress' ? 'active' : ''
}
