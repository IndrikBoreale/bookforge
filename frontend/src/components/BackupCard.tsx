import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { saveBlob, type Project } from '../api'
import { backupApi, type BackupInfo } from '../backupApi'
import { ErrorMessage } from './ErrorMessage'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'

/** Project export, automatic backups with restore, and the backup settings. */
export default function BackupCard({ project }: { project: Project }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const navigate = useNavigate()
  const slug = project.slug
  const backupList = useApiData(() => backupApi.listBackups(slug), [slug])
  const backups = backupList.data ?? []
  const settingsData = useApiData(() => backupApi.backupSettings(), [])
  const settings = settingsData.data
  const setSettings = settingsData.setData
  const [message, setMessage] = useState('')
  const { run, busy, error: actionError } = useAction()
  const error = [actionError, backupList.error, settingsData.error]

  const when = (value: string) => fmt.date(value, 'medium')
  const size = (bytes: number) => `${(bytes / 1024 / 1024).toFixed(1)} MB`

  async function act(action: () => Promise<void>) {
    setMessage('')
    await run(action)
  }

  const exportNow = () =>
    act(async () => {
      const { blob, filename } = await backupApi.exportProject(slug)
      saveBlob(blob, filename)
    })

  const backupNow = () =>
    act(async () => {
      await backupApi.createBackup(slug)
      void backupList.reload()
      setMessage(t('backup.createdNow'))
    })

  // Both books may have the same title, so the question also says when each was created.
  const question = (backup: BackupInfo) =>
    backup.other_book
      ? t('backup.confirmRestoreOther', {
          date: when(backup.created_at),
          other: backup.title,
          otherCreated: backup.book_created_at ? when(backup.book_created_at) : '?',
          title: project.title,
          titleCreated: when(project.created_at),
        })
      : t('backup.confirmRestore', { date: when(backup.created_at) })

  const restore = (backup: BackupInfo, mode: 'replace' | 'copy') => {
    if (mode === 'replace' && !window.confirm(question(backup))) return
    void act(async () => {
      const result = await backupApi.restoreBackup(slug, backup.name, mode, backup.other_book)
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
      setSettings(await backupApi.saveBackupSettings({ enabled, folder, keep }))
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
                {when(b.created_at)} · {t(`backup.reason.${b.reason}`)}
              </span>
              <span>
                {b.title} {b.other_book && <span className="badge warn">{t('backup.otherBook')}</span>}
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
