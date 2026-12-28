import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import type { ChapterDetail } from '../chaptersApi'
import { useErrorText } from './useErrorText'

type Props = { unfinished: NonNullable<ChapterDetail['unfinished']>; busy: boolean; onSeen: () => void }

/** Claude's last text failed or was interrupted by a restart, maybe while nobody was looking. */
export default function UnfinishedText({ unfinished, busy, onSeen }: Props) {
  const { t } = useTranslation()
  const errorText = useErrorText()
  const { status, stored, error } = unfinished
  return (
    <div className="row" role="status">
      <span className="hint warn">
        {stored
          ? t('chapter.unfinished.stored')
          : status === 'failed'
            ? t('chapter.unfinished.failed', { error: errorText(new ApiError(String(error?.code), error?.params as Record<string, unknown>)) })
            : t('chapter.unfinished.interrupted')}
      </span>
      <button className="small secondary" disabled={busy} onClick={onSeen}>
        {t('chapter.unfinished.seen')}
      </button>
    </div>
  )
}
