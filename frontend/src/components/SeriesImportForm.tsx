import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError } from '../api'
import { bookImportApi, isImportRunning } from '../bookImportApi'
import { useAction } from '../useApi'
import { useJob } from '../useJob'
import { ErrorMessage } from './ErrorMessage'

const POLL_MS = 3000
const ACCEPT = '.epub,.pdf,.md,.txt'

const reviewUrl = (slug: string) => `/projects/${encodeURIComponent(slug)}/import-review`

/** Progress of an imported volume (summaries and Bible suggestions), with "resume". With `review`
 * also how much waits on the review page once the import is through. */
export function ImportProgress({ slug, onDone, review = false }: { slug: string; onDone?: () => void; review?: boolean }) {
  const { t } = useTranslation()
  const { job: data, setJob, running, start, busy, error } = useJob({
    load: () => bookImportApi.status(slug),
    deps: [slug],
    isRunning: isImportRunning,
    ms: POLL_MS,
    onFinished: onDone,
  })

  if (!data || data.total === 0) return null
  if (data.done === data.total && !running) {
    if (!review || data.to_review === 0) return null
    return (
      <p className="hint">
        {t('importReview.waiting', { count: data.to_review })} <Link to={reviewUrl(slug)}>{t('tabs.importReview')}</Link>
      </p>
    )
  }
  return (
    // Stopped before the end: it waits for "resume"
    <div className={running ? 'hint' : 'hint warn'}>
      <span>{t('bookImport.progress', { done: data.done, total: data.total })}</span>{' '}
      {!running && (
        <>
          {data.interrupted && <span className="muted">{t('bookImport.interrupted')}</span>}{' '}
          {data.error && <ErrorMessage error={new ApiError(data.error)} />}
          <button
            className="small"
            disabled={busy}
            onClick={() => void start(() => bookImportApi.resume(slug), setJob)}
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
          <Link to={reviewUrl(imported)}>{t('bookImport.checkImport')}</Link> {t('bookImport.checkBook')}{' '}
          <Link to={`/projects/${encodeURIComponent(imported)}/book-info`}>{t('prefill.openBook')}</Link>
        </p>
      )}
    </div>
  )
}
