import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import { syncApi } from '../syncApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { useFormat } from '../useFormat'

/** Context sync with the private GitHub repo: status, pull and upload. */
export default function SyncCard({ onSynced }: { /** After every run, also a failed one */ onSynced?: () => void }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data: status, error: statusError, reload: refresh } = useApiData(() => syncApi.syncStatus(), [])
  const { run: act, busyKey: running, error: actionError } = useAction<'pull' | 'push'>()
  const error = [actionError, statusError]
  const [message, setMessage] = useState('')

  // On startup the backend pulls in the background; reload the status while it runs.
  useEffect(() => {
    if (status?.state !== 'busy') return
    const timer = window.setTimeout(refresh, 2000)
    return () => window.clearTimeout(timer)
  }, [status, refresh])

  if (!status) return null

  async function run(kind: 'pull' | 'push') {
    setMessage('')
    const result = await act(() => (kind === 'pull' ? syncApi.syncPull() : syncApi.syncPush()), kind)
    if (result) {
      const key = kind === 'pull' ? 'sync.result' : result.pushed ? 'sync.resultPushed' : 'sync.resultNothing'
      setMessage(t(key, { ...result }))
    }
    void refresh()
    onSynced?.()
  }

  const when = (value: string | null) => (value ? fmt.date(value, 'medium') : t('sync.never'))
  const busy = running !== null || status.state === 'busy'

  return (
    <section className="card">
      <h2>{t('sync.heading')}</h2>
      {!status.configured ? (
        <p className="muted">{t('sync.off')}</p>
      ) : (
        <>
          <p className="muted">{t('sync.intro')}</p>
          <dl>
            <dt>{t('sync.repo')}</dt>
            <dd>
              <code>{status.repo}</code> ({status.branch})
            </dd>
            <dt>{t('sync.device')}</dt>
            <dd>{status.device}</dd>
            <dt>{t('sync.lastPull')}</dt>
            <dd>{when(status.last_pull)}</dd>
            <dt>{t('sync.lastPush')}</dt>
            <dd>{when(status.last_push)}</dd>
            <dt>{t('sync.pending')}</dt>
            <dd className={status.pending ? 'bad' : 'good'}>
              {status.pending ? t('sync.pendingCount', { count: status.pending }) : t('sync.pendingNone')}
            </dd>
            {status.last_error && !error.some(Boolean) && (
              <>
                <dt>{t('sync.lastError')}</dt>
                <dd className="bad">
                  <ErrorMessage error={new ApiError(status.last_error, { detail: '' })} />
                </dd>
              </>
            )}
          </dl>
          <div className="row">
            <button disabled={busy} onClick={() => void run('push')}>
              {t('sync.push')}
            </button>
            <button className="secondary" disabled={busy} onClick={() => void run('pull')}>
              {t('sync.pull')}
            </button>
            {busy && <span className="muted">{t('sync.busy')}</span>}
            {message && <span className="good">{message}</span>}
          </div>
          <ErrorMessage error={error} />
        </>
      )}
    </section>
  )
}
