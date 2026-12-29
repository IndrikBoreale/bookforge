import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Job } from '../jobsApi'

/** What a job does and for which book, as a link to its page. */
export default function JobTitle({ job, onOpen }: { job: Job; onOpen: () => void }) {
  const { t } = useTranslation()
  return (
    <Link to={job.link} className="job-title" draggable={false} onClick={onOpen}>
      <strong>{t(`ui.job.kind.${job.kind}`)}</strong>
      {job.project_title && <span className="muted"> · {job.project_title}</span>}
      {job.chapter != null && <span className="muted"> · {t('ui.job.chapter', { n: job.chapter })}</span>}
    </Link>
  )
}
