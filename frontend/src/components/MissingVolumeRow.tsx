import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { EllipsisVertical, Unlink } from 'lucide-react'
import type { BookLanguage } from '../api'
import type { MissingVolume } from '../seriesApi'
import { useAction } from '../useApi'
import BookCover from './BookCover'
import Menu from './ui/Menu'

type Props = {
  volume: MissingVolume
  language: BookLanguage
  /** What was recorded for it on this computer. */
  cost: ReactNode
  /** Removes it from the series; the page shows an error. */
  onRemove: () => Promise<void>
}

/** A volume of the series that is not on this computer or cannot be opened, known only by the name of its folder. */
export default function MissingVolumeRow({ volume, language, cost, onRemove }: Props) {
  const { t } = useTranslation()
  const { run, busy } = useAction()
  const { slug, number } = volume
  return (
    <li className="volume-row">
      <BookCover project={{ slug, title: slug, language, cover: null }} />
      <div className="volume-main">
        <span className="muted">{t('series.volumeNumber', { number })}</span>
        <span className="volume-name">{slug}</span>
      </div>
      {cost}
      {!volume.files_here && (
        <Menu
          label={t('series.volumeMenu', { number, title: slug })}
          className="ghost icon-button"
          items={[
            {
              key: 'remove',
              label: t('series.removeVolume'),
              icon: Unlink,
              disabled: busy,
              danger: true,
              onSelect: () => {
                if (confirm(t('series.confirmRemoveMissing', { volume: slug }))) void run(onRemove)
              },
            },
          ]}
        >
          <EllipsisVertical size={18} aria-hidden />
        </Menu>
      )}
      <div className="volume-more">
        <p className="muted">{t(volume.files_here ? 'series.cannotOpen' : 'series.notHere')}</p>
      </div>
    </li>
  )
}
