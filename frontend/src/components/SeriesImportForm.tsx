import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError } from '../api'
import { bookImportApi } from '../bookImportApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'

const POLL_MS = 3000
const ACCEPT = '.epub,.pdf,.md,.txt'

/** Progress of an imported volume (summaries and Bible suggestions), with "resume". */
export function ImportProgress({ slug, onDone }: { slug: string; onDone?: () => void }) {
  const { t } = useTranslation()
  const { data, reload, setData } = useApiData(() => bookImportApi.status(slug), [slug])
  const { run, busy, error } = useAction()
  const running = data?.running ?? false
  const wasRunning = useRef(false)

  useEffect(() => {
    if (wasRunning.current && !running) onDone?.()
    wasRunning.current = running
    if (!running) return
    const timer = setInterval(() => void reload(), POLL_MS)
    return () => clearInterval(timer)
  }, [running, reload, onDone])

  if (!data || data.total === 0 || (data.done === data.total && !running)) return null
  return (
    <div className="hint">
      <span>{t('bookImport.progress', { done: data.done, total: data.total })}</span>{' '}
      {!running && (
        <>
          {data.error && <ErrorMessage error={new ApiError(data.error)} />}
          <button
            className="small"
            disabled={busy}
            onClick={async () => {
              const status = await run(() => bookImportApi.resume(slug))
              if (status) setData(status)
            }}
          >
            {t('bookImport.resume')}
          </button>
        </>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}

/** Import a book that was written outside BookForge as the next volume of a series. */
export default function SeriesImportForm({ series, onImported }: { series: string; onImported: () => void }) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [imported, setImported] = useState<string | null>(null)
  const { run, busy, error } = useAction()

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!file) return
    const form = e.currentTarget
    const project = await run(() => bookImportApi.importVolume(series, file, title.trim()))
    if (!project) return
    setImported(project.slug)
    setFile(null)
    setTitle('')
    form.reset()
    onImported()
  }

  return (
    <div className="stack">
      <form className="inline-form" onSubmit={submit}>
        <input
          type="file"
          accept={ACCEPT}
          aria-label={t('bookImport.file')}
          onChange={(e) => {
            const chosen = e.target.files?.[0] ?? null
            setFile(chosen)
            if (chosen && !title) setTitle(chosen.name.replace(/\.[^.]+$/, ''))
          }}
        />
        <input
          aria-label={t('bookImport.title')}
          placeholder={t('bookImport.title')}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <button type="submit" className="secondary" disabled={!file || busy}>
          {busy ? t('bookImport.importing') : t('bookImport.import')}
        </button>
      </form>
      <p className="muted">{t('bookImport.hint')}</p>
      <ErrorMessage error={error} />
      {imported && (
        <p className="hint">
          {t('bookImport.started')}{' '}
          <Link to={`/projects/${encodeURIComponent(imported)}/bible`}>{t('bookImport.checkBible')}</Link> {t('bookImport.checkBook')}{' '}
          <Link to={`/projects/${encodeURIComponent(imported)}/book`}>{t('prefill.openBook')}</Link>
        </p>
      )}
    </div>
  )
}
