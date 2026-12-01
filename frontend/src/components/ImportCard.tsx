import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError, api, type ArchiveInfo, type RestoreResult } from '../api'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'

/** Import a project archive (.bookforge.zip) from another device or a backup folder. */
export default function ImportCard({ onImported }: { onImported?: () => void }) {
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const [file, setFile] = useState<File | null>(null)
  const [info, setInfo] = useState<ArchiveInfo | null>(null)
  const [result, setResult] = useState<RestoreResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function choose(selected: File | null) {
    setFile(selected)
    setInfo(null)
    setResult(null)
    setError(null)
    if (!selected) return
    setBusy(true)
    try {
      setInfo(await api.inspectArchive(selected))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function run(slug: string, replace: boolean) {
    if (!file || !info) return
    if (replace && !window.confirm(t('backup.confirmReplace', { title: info.manifest.project.title }))) return
    setBusy(true)
    setError(null)
    try {
      setResult(await api.importArchive(file, slug, replace))
      setInfo(null)
      setFile(null)
      onImported?.()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
  const m = info?.manifest

  return (
    <section className="card">
      <h2>{t('backup.importHeading')}</h2>
      <p className="muted">{t('backup.importIntro')}</p>
      <input
        type="file"
        accept=".zip,application/zip"
        aria-label={t('backup.chooseFile')}
        disabled={busy}
        onChange={(e) => void choose(e.target.files?.[0] ?? null)}
      />
      {info && m && (
        <>
          <dl>
            <dt>{t('projects.title')}</dt>
            <dd>{m.project.title}</dd>
            <dt>{t('backup.created')}</dt>
            <dd>
              {dateFmt.format(new Date(m.created_at))}
              {m.device && ` · ${m.device}`} · v{m.app_version}
            </dd>
            <dt>{t('backup.content')}</dt>
            <dd>
              {t('backup.stats', { ...m.stats })}
              {m.series && (
                <>
                  <br />
                  {t('backup.seriesVolume', { volume: m.series.volume, series: m.series.title })}
                </>
              )}
            </dd>
          </dl>
          {info.exists && <p className="hint">{t('backup.exists', { slug: m.project.slug })}</p>}
          <div className="row">
            {info.exists ? (
              <>
                <button disabled={busy} onClick={() => void run(info.suggested_slug, false)}>
                  {t('backup.importCopy', { slug: info.suggested_slug })}
                </button>
                <button className="danger" disabled={busy} onClick={() => void run(m.project.slug, true)}>
                  {t('backup.importReplace')}
                </button>
              </>
            ) : (
              <button disabled={busy} onClick={() => void run(m.project.slug, false)}>
                {t('backup.import')}
              </button>
            )}
          </div>
        </>
      )}
      {result && (
        <>
          <p className="good">
            {t(result.replaced ? 'backup.replaced' : 'backup.imported')}{' '}
            <Link to={`/projects/${encodeURIComponent(result.project.slug)}`}>{result.project.title}</Link>
          </p>
          {result.warnings.map((w) => (
            <p key={w.code} className="hint">
              {errorText(new ApiError(w.code, w.params))}
            </p>
          ))}
        </>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}
