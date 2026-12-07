import { useTranslation } from 'react-i18next'
import { ApiError, type BookLanguage, type StyleFamily as Genre } from '../api'
import { isRetrainRunning, retrainApi, type StyleModelRun } from '../retrainApi'
import { ErrorMessage } from './ErrorMessage'
import RetrainSettingsForm from './RetrainSettingsForm'
import { useAction, useApiData } from '../useApi'
import { useJob } from '../useJob'
import { useErrorText } from './useErrorText'
import { useFormat } from '../useFormat'
import JobProgress from './ui/JobProgress'
import InfoTip from './ui/InfoTip'

const POLL_MS = 10_000

type Props = { language: BookLanguage; genre: Genre; onFinished?: () => void }

function duration(run: StyleModelRun): string {
  if (!run.finished_at) return '–'
  const minutes = Math.round((Date.parse(run.finished_at) - Date.parse(run.started_at)) / 60_000)
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

const pair = (a: number | null | undefined, b: number | null | undefined, digits: number) =>
  `${a == null ? '–' : a.toFixed(digits)} → ${b == null ? '–' : b.toFixed(digits)}`

/** "Train now", running status with Cancel and the run history of one language/genre (M22). */
export default function RetrainCard({ language, genre, onFinished }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const history = useApiData(() => retrainApi.history(language, genre), [language, genre])
  const status = useJob({
    load: () => retrainApi.status(),
    deps: [],
    isRunning: isRetrainRunning,
    ms: POLL_MS,
    onFinished: () => {
      void history.reload()
      onFinished?.()
    },
  })
  const { run: act, busy, error: actionError } = useAction({
    reload: () => Promise.all([status.reload(), history.reload()]),
  })
  const error = [actionError, ...status.error, history.error]
  const active = status.job?.run ?? null

  if (!status.job) return <ErrorMessage error={error} />
  const unavailable = status.job.unavailable
  const elsewhere = active && (active.language !== language || active.genre !== genre)

  return (
    <section className="card stack">
      <h3>
        {t('retrain.run.heading')} <InfoTip text={t('retrain.run.tip')} />
      </h3>
      <p className="muted">{t('retrain.run.intro')}</p>
      <RetrainSettingsForm key={`${language}-${genre}-${history.data?.length ?? 0}`} language={language} genre={genre} />
      <ErrorMessage error={error} />
      {unavailable ? (
        <p className="muted">{errorText(new ApiError(unavailable))}</p>
      ) : active ? (
        <>
        <div className="row spread">
          <span>
            {elsewhere && <strong>{`${active.language}/${t(`styleFamily.${active.genre}`)}: `}</strong>}
            {t(`retrain.run.status.${active.status}`)}
            {active.status === 'running' && active.phase && (
              <span className="muted">
                {' '}
                · {t(`retrain.run.phase.${active.phase}`, { defaultValue: active.phase })}
              </span>
            )}
          </span>
          {active.status !== 'cancelling' && (
            <button className="small secondary" disabled={busy} onClick={() => void act(() => retrainApi.cancel())}>
              {t('retrain.run.cancel')}
            </button>
          )}
        </div>
        {active.status === 'running' && (
          <JobProgress running startedAt={active.started_at} done={active.progress} total={100} />
        )}
        </>
      ) : (
        <div className="row">
          <button disabled={busy} onClick={() => void act(() => retrainApi.start(language, genre))}>
            {t('retrain.run.start')}
          </button>
        </div>
      )}

      {history.data && history.data.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>{t('retrain.run.date')}</th>
              <th>{t('retrain.run.mode')}</th>
              <th>{t('retrain.run.examplesCol')}</th>
              <th>{t('retrain.run.duration')}</th>
              <th>{t('retrain.run.loss')}</th>
              <th>{t('retrain.run.auc')}</th>
              <th>{t('retrain.run.decision')}</th>
            </tr>
          </thead>
          <tbody>
            {history.data.map((r) => (
              <tr key={r.id}>
                <td>{fmt.date(r.started_at)}</td>
                <td>{t(`retrain.run.modes.${r.mode}`)}</td>
                <td>{r.train_examples}</td>
                <td>{duration(r)}</td>
                <td>{r.result ? pair(r.result.loss_old, r.result.loss_new, 3) : '–'}</td>
                <td>{r.result ? pair(r.result.auc_old, r.result.auc_new, 2) : '–'}</td>
                <td>
                  {t(`retrain.run.status.${r.status}`)}
                  {r.result && r.status === 'kept' && (
                    <span className="muted"> · {t(`retrain.run.reason.${r.result.reason}`, { defaultValue: r.result.reason })}</span>
                  )}
                  {r.error && <span className="muted"> · {r.error}</span>}
                  {r.log_excerpt && (
                    <details>
                      <summary>{t('retrain.run.log')}</summary>
                      <pre className="preview">{r.log_excerpt}</pre>
                    </details>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
