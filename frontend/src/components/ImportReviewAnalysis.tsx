import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import type { ImportReview } from '../bookImportApi'
import { ErrorMessage } from './ErrorMessage'
import Intro from './ui/Intro'

/** Offers to let Claude merge the entries of the book: one imported before it did so by itself, or
 * one where that failed. Only on a click, as it costs money. */
export default function ImportReviewAnalysis({ review, busy, hint, onStart }: { review: ImportReview; busy: boolean; hint: ReactNode; onStart: () => void }) {
  const { t } = useTranslation()
  const failed = !!review.analysis_error
  return (
    <section className="card stack" aria-label={t('importReview.analyse')}>
      <Intro textKey={failed ? 'importReview.analysisFailed' : 'importReview.analysisIntro'} />
      {review.analysis_error && <ErrorMessage error={new ApiError(review.analysis_error)} />}
      {hint}
      <div className="row">
        <button type="button" className="secondary" disabled={busy} onClick={onStart}>
          {t(failed ? 'importReview.tryAgain' : 'importReview.analyse')}
        </button>
      </div>
    </section>
  )
}
