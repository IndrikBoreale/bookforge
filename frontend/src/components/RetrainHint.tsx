import { useTranslation } from 'react-i18next'
import { STYLE_FAMILIES, type BookLanguage, type StyleFamily } from '../api'
import { retrainApi } from '../retrainApi'
import { useApiData } from '../useApi'
import { useFormat } from '../useFormat'

/** `genre` is a project genre or a style model family; only families have a model. */
type Props = { language: BookLanguage; genre: string | null | undefined; compact?: boolean }

/** "Retraining recommended" hint for one language/family (M22); nothing when mode is off. */
export default function RetrainHint({ language, genre, compact }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const supported = !!genre && (STYLE_FAMILIES as readonly string[]).includes(genre)
  const { data } = useApiData(
    () => (supported ? retrainApi.recommendation(language, genre as StyleFamily) : Promise.resolve(null)),
    [language, genre, supported],
  )
  if (!data || !data.recommended || data.mode === 'off') return null
  if (compact) return <p className="muted small-text">{t('retrain.hint.compact')}</p>
  const next =
    data.mode === 'automatic' && !data.over_cost_cap
      ? t('retrain.hint.automatic')
      : data.mode === 'automatic'
        ? t('retrain.hint.overCap', { cost: fmt.money(data.neutral_cost_usd) })
        : t('retrain.hint.propose')
  return (
    <p className="hint">
      <strong>{t('retrain.hint.title')}</strong> {t(`retrain.hint.${data.reason}`)} {next}
    </p>
  )
}
