import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ApiError, saveBlob, type Project } from '../api'
import { backupApi, type BackupInfo, type BackupSettings } from '../backupApi'
import { deleteBackupQuestion } from './deleteBackupQuestion'
import { otherBookQuestion } from './otherBookQuestion'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import Skeleton from './ui/Skeleton'
import { useAnchor } from '../useAnchor'
import { useAction, useApiData } from '../useApi'
import { backupStatusChanged, useBackupFailure } from '../useBackupStatus'
import { useEdits } from '../useEdits'
import { useFormat } from '../useFormat'
import { useKeptAction } from '../useKeptAction'
import { useDiscardUnsavedInput, useUnsavedInput } from '../useUnsavedInput'
import Intro from './ui/Intro'

/** Until the settings are loaded; the form is not shown yet. */
const NO_SETTINGS: BackupSettings = { enabled: true, folder: '', keep: 10, resolved_folder: '' }

/** Project export, the backups with restore and delete, and the backup settings. */
export default function BackupCard({ project }: { project: Project }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const navigate = useNavigate()
  const discardUnsaved = useDiscardUnsavedInput()
  const slug = project.slug
  const backupList = useApiData(() => backupApi.listBackups(slug), [slug])
  const backups = backupList.data ?? []
  const settingsData = useApiData(() => backupApi.backupSettings(), [])
  const settings = useEdits(settingsData.data ?? NO_SETTINGS)
  const { enabled, folder, keep, resolved_folder } = settings.values
  const form = useRef<HTMLFormElement>(null)
  const [message, setMessage] = useState('')
  const action = useAction()
  const saving = useAction()
  const exporting = useKeptAction(`backup/${slug}`)
  const busy = action.busy || saving.busy || exporting.busy
  const anchor = useAnchor('backup')
  const failure = useBackupFailure(slug)

  const when = (value: string) => fmt.date(value, 'medium')
  const size = (bytes: number) => `${(bytes / 1024 / 1024).toFixed(1)} MB`

  async function act(work: () => Promise<void>, run = action.run) {
    setMessage('')
    for (const other of [action, saving, exporting]) other.clearError()
    await run(work)
  }

  const exportNow = () =>
    act(async () => {
      const { blob, filename } = await backupApi.exportProject(slug)
      saveBlob(blob, filename)
    }, exporting.run)

  const backupNow = () =>
    act(async () => {
      await backupApi.createBackup(slug)
      backupStatusChanged()
      void backupList.reload()
      setMessage(t('backup.createdNow'))
    })

  const question = (backup: BackupInfo) => {
    const text = backup.other_book
      ? otherBookQuestion(t, when, project, backup)
      : t('backup.confirmRestore', { date: when(backup.created_at) })
    // They are no part of the project, but the page is loaded anew
    return settings.dirty ? `${text}\n\n${t('backup.settingsUnsaved')}` : text
  }

  const restore = (backup: BackupInfo, mode: 'replace' | 'copy') => {
    if (mode === 'replace' && !window.confirm(question(backup))) return
    void act(async () => {
      const result = await backupApi.restoreBackup(slug, backup.name, mode, backup.other_book)
      if (mode === 'replace') {
        // Every tab holds project data; reload everything from the restored state. Input that was
        // not saved belongs to the replaced state: nothing to ask about.
        discardUnsaved()
        window.location.reload()
      } else {
        navigate(`/projects/${encodeURIComponent(result.project.slug)}`)
      }
    })
  }

  const remove = (backup: BackupInfo) => {
    if (!window.confirm(deleteBackupQuestion(t, when, project, backup))) return
    void act(async () => {
      try {
        await backupApi.deleteBackup(slug, backup.name)
      } catch (err) {
        // Deleted elsewhere: the list is out of date
        if (err instanceof ApiError && err.code === 'backup.not_found') await backupList.reload()
        throw err
      }
      await backupList.reload()
      setMessage(t('backup.deleted'))
    })
  }

  function change(patch: Partial<BackupSettings>) {
    settings.edit(patch)
    setMessage('')
  }

  async function store() {
    settingsData.setData(await backupApi.saveBackupSettings({ enabled, folder, keep }))
    settings.stored(settings.values)
    backupStatusChanged()
    setMessage(t('common.saved'))
    // The backups of another folder now
    void backupList.reload()
  }

  useUnsavedInput({
    dirty: settings.dirty,
    busy: action.busy || saving.busy,
    onSave: () => saving.attempt(store),
    onDiscard: settings.discard,
    form,
  })

  function saveSettings(e: FormEvent) {
    e.preventDefault()
    setMessage('')
    action.clearError()
    exporting.clearError()
    void saving.run(store)
  }

  return (
    <section className="card" {...anchor}>
      <h3>{t('backup.heading')}</h3>
      <Intro textKey="backup.intro" />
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
      <ErrorMessage error={backupList.error} />
      {!backupList.data ? (
        // Not "no backups yet": nothing is known so far, or they could not be read
        !backupList.error && <Skeleton lines={2} />
      ) : backups.length === 0 ? (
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
                <button className="danger" disabled={busy} onClick={() => remove(b)}>
                  {t('common.delete')}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      <ErrorMessage error={[action.error, exporting.error]} />

      {settingsData.data && (
        <Collapsible
          id="auto-backup"
          inner
          title={t('backup.settingsHeading')}
          state={settingsData.data.enabled ? t('backup.stateOn', { keep: settingsData.data.keep }) : t('backup.stateOff')}
          tip={`${t('backup.settingsTip')} ${t('backup.keepHint')}`}
          unsaved={settings.dirty}
          // A backup that failed or a folder that cannot be read is put right here
          reasons={[!!failure, !!backupList.error, !!saving.error]}
        >
          <form ref={form} className="stack" onSubmit={saveSettings}>
            <p className="muted">{t('backup.settingsIntro')}</p>
            <label className="check">
              <input type="checkbox" checked={enabled} onChange={(e) => change({ enabled: e.target.checked })} />
              {t('backup.enabled')}
            </label>
            <label>
              {t('backup.folder')}
              <input
                value={folder}
                placeholder={resolved_folder}
                onChange={(e) => change({ folder: e.target.value })}
              />
            </label>
            <p className="muted">
              {t('backup.folderNow')} <code>{resolved_folder}</code>
            </p>
            <label>
              {t('backup.keep')}
              <input
                type="number"
                min={1}
                max={500}
                value={keep}
                onChange={(e) => change({ keep: Number(e.target.value) })}
              />
            </label>
            <div className="row">
              <button type="submit" disabled={busy}>
                {t('common.save')}
              </button>
            </div>
            <ErrorMessage error={saving.error} />
          </form>
        </Collapsible>
      )}
      <ErrorMessage error={settingsData.error} />
    </section>
  )
}
