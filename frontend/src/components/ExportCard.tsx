import { useTranslation } from 'react-i18next'
import { saveBlob } from '../api'
import { bookApi, type ExportFormat, type Preflight } from '../bookApi'
import type { useAction } from '../useApi'
import { useAnchor } from '../useAnchor'
import { useFormat } from '../useFormat'
import { ErrorMessage } from './ErrorMessage'

type Props = {
  slug: string
  // Owned by the page, which reloads it when another part changes the book.
  preflight: Preflight | null
  preflightError: unknown
  // Owned by the page, so a review cannot start during an export.
  exportAction: ReturnType<typeof useAction<ExportFormat>>
  reviewBusy: boolean
}

/** Preflight and export as Word, EPUB and Markdown. */
export default function ExportCard({ slug, preflight, preflightError, exportAction, reviewBusy }: Props) {
  const { t } = useTranslation()
  const exportAnchor = useAnchor('export')
  const fmt = useFormat()
  const busy = reviewBusy || exportAction.busy
  const exportError = [exportAction.error, preflightError]

  async function download(fmt: ExportFormat) {
    await exportAction.run(async () => {
      const { blob, filename } = await bookApi.exportBook(slug, fmt)
      saveBlob(blob, filename)
    }, fmt)
  }

  return (
    <section className="card stack" {...exportAnchor}>
      <h3>{t('book.export')}</h3>
      <p className="muted">{t('book.exportIntro')}</p>
      {preflight && (
        <>
          <p>{t('book.exportSummary', { chapters: preflight.chapters, words: fmt.number(preflight.words) })}</p>
          {preflight.words_min != null && (
            <p className="row">
              <span className="meter">
                <span style={{ width: `${Math.min(100, (preflight.words / preflight.words_min) * 100)}%` }} />
              </span>
              <span className="muted">
                {t('lengthLimits.progress', { words: fmt.number(preflight.words), min: fmt.number(preflight.words_min) })}
              </span>
            </p>
          )}
          {preflight.items.length > 0 && (
            <ul className="preflight">
              {preflight.items.map((item, i) => (
                <li key={i} className={item.severity}>
                  <span className="badge">{t(`preflightSeverity.${item.severity}`)}</span>
                  {t(`errors.${item.code}`, item.params as Record<string, string>)}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <div className="row">
        <button disabled={busy || !preflight?.ok} onClick={() => void download('docx')}>
          {exportAction.busyKey === 'docx' ? t('book.exporting') : t('book.exportDocx')}
        </button>
        <button className="secondary" disabled={busy || !preflight?.ok} onClick={() => void download('epub')}>
          {t('book.exportEpub')}
        </button>
        <button className="secondary" disabled={busy || !preflight?.ok} onClick={() => void download('md')}>
          {t('book.exportMd')}
        </button>
      </div>
      <p className="hint">{t('book.kindleHint')}</p>
      <ErrorMessage error={exportError} />
    </section>
  )
}
