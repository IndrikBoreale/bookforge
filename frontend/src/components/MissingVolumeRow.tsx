import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { MissingVolume } from '../seriesApi'
import { useAction } from '../useApi'

type Props = {
  volume: MissingVolume
  /** What was recorded for it on this computer. */
  cost: ReactNode
  /** Removes it from the series; the page shows an error. */
  onRemove: () => Promise<void>
}

/** A volume of the series that is not on this computer or cannot be opened, known only by the name of its folder. */
export default function MissingVolumeRow({ volume, cost, onRemove }: Props) {
  const { t } = useTranslation()
  const { run, busy } = useAction()
  return (
    <li>
      <div className="library-head">
        <span className="badge">{t('series.volumeNumber', { number: volume.number })}</span>
        <span>{volume.slug}</span>
        {cost}
      </div>
      <p className="muted">{t(volume.files_here ? 'series.cannotOpen' : 'series.notHere')}</p>
      {!volume.files_here && (
        <div className="row">
          <button
            className="small danger"
            disabled={busy}
            onClick={() => {
              if (confirm(t('series.confirmRemoveMissing', { volume: volume.slug }))) void run(onRemove)
            }}
          >
            {t('series.removeVolume')}
          </button>
        </div>
      )}
    </li>
  )
}
