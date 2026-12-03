import { useTranslation } from 'react-i18next'
import { GENRES, type BookLanguage, type Genre } from '../api'
import { retrainApi } from '../retrainApi'
import { useApiData } from '../useApi'

type Props = { language: BookLanguage; genre: Genre | null | undefined; compact?: boolean }

/** "Retraining recommended" hint for one language/genre (M22); nothing when mode is off. */
export default function RetrainHint({ language, genre, compact }: Props) {
  const { t, i18n } = useTranslation()
  const supported = !!genre && (GENRES as readonly string[]).includes(genre)
  const { data } = useApiData(
    () => (supported ? retrainApi.recommendation(language, genre as Genre) : Promise.resolve(null)),
    [language, genre, supported],
  )
  if (!data || !data.recommended || data.mode === 'off') return null
  if (compact) return <p className="muted small-text">{t('retrain.hint.compact')}</p>
  const money = new Intl.NumberFormat(i18n.language, { style: 'currency', currency: 'USD' })
  const next =
    data.mode === 'automatic' && !data.over_cost_cap
      ? t('retrain.hint.automatic')
      : data.mode === 'automatic'
        ? t('retrain.hint.overCap', { cost: money.format(data.neutral_cost_usd) })
        : t('retrain.hint.propose')
  return (
    <p className="hint">
      <strong>{t('retrain.hint.title')}</strong> {t(`retrain.hint.${data.reason}`)} {next}
    </p>
  )
}
