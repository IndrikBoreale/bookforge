import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { scriptReviewApi, type ScriptReviewStatus } from '../scriptReviewApi'
import { useApiData } from '../useApi'

const BLOCKING: ScriptReviewStatus[] = ['not_analyzed', 'stale', 'needs_resolution']

/** Shows why writing from the script is blocked, with a link to the Script tab. */
export default function ScriptGateHint({ slug }: { slug: string }) {
  const { t } = useTranslation()
  // Errors are ignored: without the review status the hint simply stays hidden.
  const { data: review } = useApiData(() => scriptReviewApi.getScriptReview(slug), [slug])

  if (!review || !BLOCKING.includes(review.status)) return null
  return (
    // Not analysed yet is just the next step; the others stop what was possible before
    <p className={review.status === 'not_analyzed' ? 'hint' : 'hint warn'} role="status">
      {t(`scriptReview.blocked.${review.status}`, { count: review.open_count })}{' '}
      <Link to={`/projects/${encodeURIComponent(slug)}/script`}>{t('scriptReview.openScript')}</Link>
    </p>
  )
}
