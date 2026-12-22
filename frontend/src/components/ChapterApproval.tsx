import { useTranslation } from 'react-i18next'

type Props = {
  locked: boolean
  /** A plot variant shares this chapter with its original: it stays as it is */
  shared: boolean
  isTranslation: boolean
  summary: string
  hasDraft: boolean
  busy: string | null
  canApprove: boolean
  onReopen: () => void
  onDelete: () => void
}

/** Closing card: summary and reopen for approved chapters, otherwise the approval hint and delete
 * (approving itself is the step bar's last action). */
export default function ChapterApproval({ locked, shared, isTranslation, summary, hasDraft, canApprove, busy, onReopen, onDelete }: Props) {
  const { t } = useTranslation()
  return (
    <section className="card stack">
      {locked ? (
        <>
          {summary && (
            <>
              <h3>{t('chapter.summary')}</h3>
              <div className="summary">{summary}</div>
            </>
          )}
          {shared ? (
            <p className="hint">{t('variants.chapterShared')}</p>
          ) : (
            <div className="row">
              <button className="secondary" disabled={!!busy} onClick={onReopen}>
                {t('chapter.reopen')}
              </button>
            </div>
          )}
        </>
      ) : (
        <>
          <p className="muted">{isTranslation ? t('translation.approveIntro') : t('chapter.approveIntro')}</p>
          {hasDraft && !canApprove && <p className="hint">{t('chapter.autoCheckFirst')}</p>}
          <div className="row">
            <button className="danger" disabled={!!busy} onClick={onDelete}>
              {t('chapter.delete')}
            </button>
          </div>
        </>
      )}
    </section>
  )
}
