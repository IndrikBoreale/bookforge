import { useTranslation } from 'react-i18next'
import type { BookLanguage, StyleFamily } from '../api'
import { retrainApi } from '../retrainApi'
import { useApiData } from '../useApi'
import { useFormat } from '../useFormat'

/** `family` is the style model family (`useStyleFamily` for a project); none, no hint. */
type Props = { language: BookLanguage; family: StyleFamily | null | undefined; compact?: boolean }

/** "Retraining recommended" hint for one language/family (M22); nothing when mode is off. */
export default function RetrainHint({ language, family, compact }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data } = useApiData(
    () => (family ? retrainApi.recommendation(language, family) : Promise.resolve(null)),
    [language, family],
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
