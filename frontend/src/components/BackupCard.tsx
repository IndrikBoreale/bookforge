import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { api, saveBlob, type BackupInfo, type BackupSettings, type Project } from '../api'
import { ErrorMessage } from './ErrorMessage'

/** Project export, automatic backups with restore, and the backup settings. */
export default function BackupCard({ project }: { project: Project }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const slug = project.slug
  const [backups, setBackups] = useState<BackupInfo[]>([])
  const [settings, setSettings] = useState<BackupSettings | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState<unknown>(null)

  const load = useCallback(() => {
    api.listBackups(slug).then(setBackups).catch(setError)
  }, [slug])

  useEffect(() => {
    load()
    api.backupSettings().then(setSettings).catch(setError)
  }, [load])

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
  const fmt = (value: string) => dateFmt.format(new Date(value))
  const size = (bytes: number) => `${(bytes / 1024 / 1024).toFixed(1)} MB`

  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    setMessage('')
    try {
      await action()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const exportNow = () =>
    act(async () => {
      const { blob, filename } = await api.exportProject(slug)
      saveBlob(blob, filename)
    })

  const backupNow = () =>
    act(async () => {
      await api.createBackup(slug)
      load()
      setMessage(t('backup.createdNow'))
    })

  const restore = (backup: BackupInfo, mode: 'replace' | 'copy') => {
    if (mode === 'replace' && !window.confirm(t('backup.confirmRestore', { date: fmt(backup.created_at) })))
      return
    void act(async () => {
      const result = await api.restoreBackup(slug, backup.name, mode)
      if (mode === 'replace') {
        // Every tab holds project data; reload everything from the restored state.
        window.location.reload()
      } else {
        navigate(`/projects/${encodeURIComponent(result.project.slug)}`)
      }
    })
  }

  function saveSettings(e: FormEvent) {
    e.preventDefault()
    if (!settings) return
    void act(async () => {
      const { enabled, folder, keep } = settings
      setSettings(await api.saveBackupSettings({ enabled, folder, keep }))
      setMessage(t('common.saved'))
    })
  }

  return (
    <section className="card">
      <h3>{t('backup.heading')}</h3>
      <p className="muted">{t('backup.intro')}</p>
      <div className="row">
        <button disabled={busy} onClick={() => void exportNow()}>
          {t('backup.export')}
        </button>
        <button className="secondary" disabled={busy} onClick={() => void backupNow()}>
          {t('backup.backupNow')}
        </button>
        {message && <span className="good">{message}</span>}
      </div>

      <h4>{t('backup.listHeading')}</h4>
      {backups.length === 0 ? (
        <p className="muted">{t('backup.none')}</p>
      ) : (
        <ul className="project-list">
          {backups.map((b) => (
            <li key={b.name}>
              <span>
                {fmt(b.created_at)} · {t(`backup.reason.${b.reason}`)}
              </span>
              <span className="muted">
                {t('backup.listStats', { approved: b.approved, chapters: b.chapters, words: b.words })} ·{' '}
                {size(b.size)}
              </span>
              <span className="row">
                <button className="danger" disabled={busy} onClick={() => restore(b, 'replace')}>
                  {t('backup.restore')}
                </button>
                <button className="secondary" disabled={busy} onClick={() => restore(b, 'copy')}>
                  {t('backup.restoreCopy')}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {settings && (
        <form className="stack" onSubmit={saveSettings}>
          <h4>{t('backup.settingsHeading')}</h4>
          <p className="muted">{t('backup.settingsIntro')}</p>
          <label className="check">
            <input
              type="checkbox"
              checked={settings.enabled}
              onChange={(e) => setSettings({ ...settings, enabled: e.target.checked })}
            />
            {t('backup.enabled')}
          </label>
          <label>
            {t('backup.folder')}
            <input
              value={settings.folder}
              placeholder={settings.resolved_folder}
              onChange={(e) => setSettings({ ...settings, folder: e.target.value })}
            />
          </label>
          <p className="muted">
            {t('backup.folderNow')} <code>{settings.resolved_folder}</code>
          </p>
          <label>
            {t('backup.keep')}
            <input
              type="number"
              min={1}
              max={500}
              value={settings.keep}
              onChange={(e) => setSettings({ ...settings, keep: Number(e.target.value) })}
            />
          </label>
          <div className="row">
            <button type="submit" disabled={busy}>
              {t('common.save')}
            </button>
          </div>
        </form>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}
