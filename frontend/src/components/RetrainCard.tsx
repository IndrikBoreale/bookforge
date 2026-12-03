import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, type BookLanguage, type Genre } from '../api'
import { retrainApi, type StyleModelRun } from '../retrainApi'
import { ErrorMessage } from './ErrorMessage'
import RetrainSettingsForm from './RetrainSettingsForm'
import { useAction, useApiData } from '../useApi'
import { useErrorText } from './useErrorText'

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
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const status = useApiData(() => retrainApi.status(), [])
  const history = useApiData(() => retrainApi.history(language, genre), [language, genre])
  const { run, busy, error: actionError } = useAction()
  const error = actionError ?? status.error ?? history.error
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  const active = status.data?.run ?? null
  const wasActive = useRef(false)
  const reloadStatus = status.reload
  const reloadHistory = history.reload
  useEffect(() => {
    if (wasActive.current && !active) {
      void reloadHistory()
      onFinished?.()
    }
    wasActive.current = !!active
    if (!active) return
    const timer = setInterval(() => void reloadStatus(), POLL_MS)
    return () => clearInterval(timer)
  }, [active, reloadStatus, reloadHistory, onFinished])

  async function act(action: () => Promise<unknown>) {
    const result = await run(action)
    if (result) await Promise.all([reloadStatus(), reloadHistory()])
  }

  if (!status.data) return <ErrorMessage error={error} />
  const unavailable = status.data.unavailable
  const elsewhere = active && (active.language !== language || active.genre !== genre)

  return (
    <section className="card stack">
      <h3>{t('retrain.run.heading')}</h3>
      <p className="muted">{t('retrain.run.intro')}</p>
      <RetrainSettingsForm key={`${language}-${genre}-${history.data?.length ?? 0}`} language={language} genre={genre} />
      <ErrorMessage error={error} />
      {unavailable ? (
        <p className="muted">{errorText(new ApiError(unavailable))}</p>
      ) : active ? (
        <div className="row spread">
          <span>
            {elsewhere && <strong>{`${active.language}/${t(`genre.${active.genre}`)}: `}</strong>}
            {t(`retrain.run.status.${active.status}`)}
            {active.status === 'running' && active.phase && (
              <span className="muted">
                {' '}
                · {t(`retrain.run.phase.${active.phase}`, { defaultValue: active.phase })} {active.progress} %
              </span>
            )}
          </span>
          {active.status !== 'cancelling' && (
            <button className="small secondary" disabled={busy} onClick={() => void act(() => retrainApi.cancel())}>
              {t('retrain.run.cancel')}
            </button>
          )}
        </div>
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
                <td>{dateFmt.format(new Date(r.started_at))}</td>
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
