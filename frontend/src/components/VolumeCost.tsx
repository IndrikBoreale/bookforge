import { useTranslation } from 'react-i18next'
import type { SeriesCosts } from '../seriesApi'
import { useFormat } from '../useFormat'

/** What a volume has cost so far; a dash as long as it is not known. */
export default function VolumeCost({ costs, volume }: { costs: SeriesCosts | null; volume: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const own = costs?.volumes.find((v) => v.slug === volume)
  return (
    <span className="muted">
      {t('series.cost', { cost: own ? fmt.money(own.cost_usd) : '–' })}
      {!!own?.translations_usd && ` ${t('series.costTranslations', { cost: fmt.money(own.translations_usd) })}`}
    </span>
  )
}
