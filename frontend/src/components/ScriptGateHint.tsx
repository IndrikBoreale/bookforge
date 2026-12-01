import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, type ScriptReviewStatus } from '../api'

const BLOCKING: ScriptReviewStatus[] = ['not_analyzed', 'stale', 'needs_resolution']

/** Shows why writing from the script is blocked, with a link to the Script tab. */
export default function ScriptGateHint({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const [state, setState] = useState<{ status: ScriptReviewStatus; open: number } | null>(null)

  useEffect(() => {
    api
      .getScriptReview(slug)
      .then((r) => setState({ status: r.status, open: r.open_count }))
      .catch(() => setState(null))
  }, [slug])

  if (!state || !BLOCKING.includes(state.status)) return null
  return (
    <p className="hint" role="status">
      {t(`scriptReview.blocked.${state.status}`, { count: state.open })}{' '}
      <Link to={`/projects/${encodeURIComponent(slug)}/script`}>{t('scriptReview.openScript')}</Link>
    </p>
  )
}
