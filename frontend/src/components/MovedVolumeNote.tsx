import { useTranslation } from 'react-i18next'
import type { NoLongerSeen, SeriesDetail } from '../seriesApi'

type Props = {
  series: SeriesDetail
  hidden: NoLongerSeen[]
  onClose: () => void
}

/** Under a volume that was just moved: which volumes no longer see which entries of the series Bible. */
export default function MovedVolumeNote({ series, hidden, onClose }: Props) {
  const { t } = useTranslation()
  const lines = hidden.filter((v) => series.volumes.includes(v.slug))
  if (!lines.length) return null
  return (
    <div className="hint warn" role="status">
      <strong>{t('series.movedHidden')}</strong>
      <ul>
        {lines.map(({ slug, entries }) => (
          <li key={slug}>
            {t('series.movedHiddenIn', {
              number: series.volumes.indexOf(slug) + 1,
              title: series.volume_info.find((v) => v.slug === slug)?.title ?? slug,
              names: entries.join(', '),
            })}
          </li>
        ))}
      </ul>
      <p>{t('series.movedHiddenHelp')}</p>
      <button type="button" className="small secondary" onClick={onClose}>
        {t('series.closeNote')}
      </button>
    </div>
  )
}
