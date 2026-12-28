import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError } from '../api'
import { useBackupFailure } from '../useBackupStatus'
import { useFormat } from '../useFormat'
import { useErrorText } from './useErrorText'

/** Above the tabs of a project: its last automatic backup failed, until a backup works again. */
export default function BackupNote({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const failure = useBackupFailure(slug)
  if (!failure) return null
  return (
    <p className="hint warn" role="status">
      <strong>{t('backup.failed', { date: fmt.date(failure.at, 'medium') })}</strong>{' '}
      {errorText(new ApiError(failure.code, failure.params))} {t('backup.failedUntil')}{' '}
      <Link to={`/projects/${encodeURIComponent(slug)}/settings#backup`}>{t('backup.toCard')}</Link>
    </p>
  )
}
