import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError } from '../api'
import { backupApi, type ArchiveInfo, type RestoreResult } from '../backupApi'
import { otherBookQuestion } from './otherBookQuestion'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { useAction } from '../useApi'
import { useFormat } from '../useFormat'

/** Import a project archive (.bookforge.zip) from another device or a backup folder. */
export default function ImportCard({ onImported, onBusy }: { onImported?: () => void; onBusy?: (busy: boolean) => void }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const [file, setFile] = useState<File | null>(null)
  const [info, setInfo] = useState<ArchiveInfo | null>(null)
  const [result, setResult] = useState<RestoreResult | null>(null)
  const { run: act, busy, error, clearError } = useAction()
  useEffect(() => onBusy?.(busy), [onBusy, busy])

  async function choose(selected: File | null) {
    setFile(selected)
    setInfo(null)
    setResult(null)
    clearError()
    if (!selected) return
    const inspected = await act(() => backupApi.inspectArchive(selected))
    if (inspected) setInfo(inspected)
  }

  const question = ({ manifest, existing, book_created_at }: ArchiveInfo) =>
    existing?.other_book
      ? otherBookQuestion(t, (value) => fmt.date(value, 'medium'), existing, {
          title: manifest.project.title,
          created_at: manifest.created_at,
          book_created_at,
        })
      : t('backup.confirmReplace', { title: existing?.title ?? '' })

  async function run(slug: string, replace: boolean) {
    if (!file || !info) return
    const otherBook = info.existing?.other_book ?? false
    if (replace && !window.confirm(question(info))) return
    const imported = await act(() => backupApi.importArchive(file, slug, replace, replace && otherBook))
    if (!imported) return
    setResult(imported)
    setInfo(null)
    setFile(null)
    onImported?.()
  }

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
              {fmt.date(m.created_at, 'medium')}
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
          {info.exists && <p className="hint warn">{t('backup.exists', { slug: m.project.slug })}</p>}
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
            <p key={w.code} className="hint warn">
              {errorText(new ApiError(w.code, w.params))}
            </p>
          ))}
        </>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}
