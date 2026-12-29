import { useTranslation } from 'react-i18next'
import { Play } from 'lucide-react'
import { ApiError } from '../api'
import { jobsApi } from '../jobsApi'
import { useAction } from '../useApi'
import { useJobs } from '../useJobs'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'
import { useErrorText } from './useErrorText'

/** Why the queue does not go on by itself (`JobList.held`), with the button that lets it. */
export default function QueueHeld({ reason }: { reason: string }) {
  const { t } = useTranslation()
  const errorText = useErrorText()
  const { show } = useJobs()
  const { run, busy, error } = useAction()
  return (
    <div className="hint warn queue-held">
      <p>
        <strong>{t('queue.held')}</strong> <InfoTip text={t('queue.heldTip')} />
      </p>
      <p>{reason === 'restart' ? t('queue.heldRestart') : reason === 'other' ? t('queue.heldOther') : t('queue.heldError', { error: errorText(new ApiError(reason)) })}</p>
      <button
        type="button"
        className="small"
        disabled={busy || reason === 'other'}
        title={t('queue.resumeTip')}
        onClick={() => void run(async () => show(await jobsApi.resume()))}
      >
        <Play size={14} aria-hidden /> {t('queue.resume')}
      </button>
      <ErrorMessage error={error} />
    </div>
  )
}
