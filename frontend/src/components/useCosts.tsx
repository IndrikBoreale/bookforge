import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { costsApi, type CostAction, type CostEstimate } from '../costsApi'

export function useMoney() {
  const { i18n } = useTranslation()
  const fmt = new Intl.NumberFormat(i18n.language, {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
  const small = new Intl.NumberFormat(i18n.language, {
    style: 'currency',
    currency: 'USD',
    maximumSignificantDigits: 2,
  })
  return (value: number) => (value > 0 && value < 0.01 ? small.format(value) : fmt.format(value))
}

/**
 * Cost estimate shown before an expensive Claude action (M13).
 * Returns the hint to render and a check to call before starting the action: if the
 * estimate would exceed the project budget, the author has to confirm first.
 */
export function useCostEstimate(
  slug: string,
  action: CostAction,
  chapter?: number,
  enabled = true,
): { hint: ReactNode; confirmBudget: () => boolean } {
  const { t, i18n } = useTranslation()
  const money = useMoney()
  const [estimate, setEstimate] = useState<CostEstimate | null>(null)

  useEffect(() => {
    if (!enabled) return
    let active = true
    costsApi
      .estimateCost(slug, action, chapter)
      .then((e) => active && setEstimate(e))
      // The estimate is only a hint; without it the action still works.
      .catch(() => active && setEstimate(null))
    return () => {
      active = false
    }
  }, [slug, action, chapter, enabled])

  if (!enabled || !estimate) return { hint: null, confirmBudget: () => true }

  const num = new Intl.NumberFormat(i18n.language)
  const budget = {
    spent: money(estimate.budget.spent_usd),
    limit: money(estimate.budget.limit_usd ?? 0),
  }
  const hint = (
    <p className="muted cost-estimate">
      {t('costs.estimate', {
        cost: money(estimate.cost_usd),
        input: num.format(estimate.input_tokens),
        output: num.format(estimate.output_tokens),
        batch: estimate.batch ? t('costs.estimateBatch') : '',
      })}
      {estimate.exceeds_budget && (
        <>
          {' '}
          <strong className="warning-text">{t('costs.estimateExceeds', budget)}</strong>
        </>
      )}
    </p>
  )
  const confirmBudget = () =>
    !estimate.exceeds_budget ||
    // Already used up: the backend asks for its own confirmation, don't ask twice.
    estimate.budget.state === 'exceeded' ||
    window.confirm(t('costs.estimateConfirm', { cost: money(estimate.cost_usd), ...budget }))
  return { hint, confirmBudget }
}

export function useActionLabel() {
  const { t } = useTranslation()
  return (key: string) => t(`costs.actions.${key}`, { defaultValue: key })
}
