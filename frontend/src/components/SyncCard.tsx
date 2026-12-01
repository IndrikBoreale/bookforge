import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, api, type SyncResult, type SyncStatus } from '../api'
import { ErrorMessage } from './ErrorMessage'

/** Kontext-Sync mit dem privaten GitHub-Repo: Status, Holen und Hochladen. */
export default function SyncCard({ onSynced }: { onSynced?: () => void }) {
  const { t, i18n } = useTranslation()
  const [status, setStatus] = useState<SyncStatus | null>(null)
  const [running, setRunning] = useState<'pull' | 'push' | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState<unknown>(null)

  const refresh = useCallback(() => {
    api.syncStatus().then(setStatus).catch(setError)
  }, [])

  useEffect(refresh, [refresh])

  // Beim Start holt das Backend im Hintergrund; solange es läuft, Status nachladen.
  useEffect(() => {
    if (status?.state !== 'busy') return
    const timer = window.setTimeout(refresh, 2000)
    return () => window.clearTimeout(timer)
  }, [status, refresh])

  if (!status) return null

  async function run(kind: 'pull' | 'push') {
    setRunning(kind)
    setError(null)
    setMessage('')
    try {
      const result: SyncResult = kind === 'pull' ? await api.syncPull() : await api.syncPush()
      const key = kind === 'pull' ? 'sync.result' : result.pushed ? 'sync.resultPushed' : 'sync.resultNothing'
      setMessage(t(key, { ...result }))
      onSynced?.()
    } catch (err) {
      setError(err)
    } finally {
      setRunning(null)
      refresh()
    }
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
  const when = (value: string | null) => (value ? dateFmt.format(new Date(value)) : t('sync.never'))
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
            {status.last_error && !error && (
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
