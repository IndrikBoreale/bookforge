import { useTranslation } from 'react-i18next'

type Props = {
  locked: boolean
  isTranslation: boolean
  summary: string
  hasDraft: boolean
  canApprove: boolean
  busy: string | null
  autopilotRunning: boolean
  onReopen: () => void
  onApprove: () => void
  onDelete: () => void
}

/** Closing card: summary and reopen for approved chapters, otherwise approve and delete. */
export default function ChapterApproval({ locked, isTranslation, summary, hasDraft, canApprove, busy, autopilotRunning, onReopen, onApprove, onDelete }: Props) {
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
          <div className="row">
            <button className="secondary" disabled={!!busy} onClick={onReopen}>
              {t('chapter.reopen')}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="muted">{isTranslation ? t('translation.approveIntro') : t('chapter.approveIntro')}</p>
          {hasDraft && !canApprove && <p className="hint">{t('chapter.autoCheckFirst')}</p>}
          <div className="row">
            <button disabled={!!busy || !hasDraft || !canApprove || autopilotRunning} onClick={onApprove}>
              {busy === 'approve' ? t('chapter.working') : t('chapter.approve')}
            </button>
            <button className="danger" disabled={!!busy} onClick={onDelete}>
              {t('chapter.delete')}
            </button>
          </div>
        </>
      )}
    </section>
  )
}
