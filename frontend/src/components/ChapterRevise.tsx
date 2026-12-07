import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

type Props = {
  isTranslation: boolean
  feedback: string
  setFeedback: (value: string) => void
  costHint: ReactNode
  busy: string | null
  autopilotRunning: boolean
  onRetranslate: () => void
  onRewrite: (withFeedback: boolean) => void
}

/** Revise panel: retranslate a translated chapter, or rewrite an original one with or without feedback. */
export default function ChapterRevise({ isTranslation, feedback, setFeedback, costHint, busy, autopilotRunning, onRetranslate, onRewrite }: Props) {
  const { t } = useTranslation()
  if (isTranslation)
    return (
      <div className="stack">
        <textarea rows={3} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder={t('translation.feedbackPlaceholder')} />
        {costHint}
        <div className="row">
          <button className="secondary" disabled={!!busy} onClick={onRetranslate}>
            {busy === 'retranslate' ? t('common.working') : feedback.trim() ? t('translation.retranslateWithFeedback') : t('translation.retranslateFresh')}
          </button>
        </div>
      </div>
    )
  return (
    <div className="stack">
      <textarea rows={4} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder={t('chapter.feedbackPlaceholder')} />
      {costHint}
      <div className="row">
        <button className="secondary" disabled={!!busy || autopilotRunning || !feedback.trim()} onClick={() => onRewrite(true)}>
          {t('chapter.rewrite')}
        </button>
        <button className="secondary" disabled={!!busy || autopilotRunning} onClick={() => onRewrite(false)}>
          {t('chapter.rewriteFresh')}
        </button>
      </div>
    </div>
  )
}
