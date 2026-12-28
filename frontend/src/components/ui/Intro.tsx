import { useTranslation } from 'react-i18next'
import InfoTip from './InfoTip'

/** What a section is for in one sentence (`textKey`); everything else (`<textKey>More`) is behind the info icon. */
export default function Intro({ textKey, params = {}, small }: { textKey: string; params?: Record<string, unknown>; small?: boolean }) {
  const { t } = useTranslation()
  return (
    <p className={small ? 'muted small-text' : 'muted'}>
      {t(textKey, params)} <InfoTip text={t(`${textKey}More`, params)} />
    </p>
  )
}
