import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useFormat } from '../useFormat'
import { ask } from '../useLoss'
import { costsApi, type CostAction, type CostEstimate } from '../costsApi'

/** USD amounts in the UI language; same as `useFormat().money`. */
export function useMoney() {
  return useFormat().money
}

/**
 * Cost estimate shown before an expensive Claude action (M13).
 * Returns the hint to render and a check to call before starting the action: if the
 * estimate would exceed the project budget, the author has to confirm first. `loss` (`useLoss`)
 * is asked in the same question, also within the budget.
 */
export function useCostEstimate(
  slug: string,
  action: CostAction,
  chapter?: number,
  enabled = true,
): { hint: ReactNode; confirmBudget: (loss?: string) => boolean } {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = fmt.money
  const confirm = useBudgetConfirm()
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

  if (!enabled || !estimate) return { hint: null, confirmBudget: (loss = '') => ask(loss) }

  const budget = {
    spent: money(estimate.budget.spent_usd),
    limit: money(estimate.budget.limit_usd ?? 0),
  }
  const hint = (
    <p className="muted cost-estimate">
      {t('costs.estimate', {
        cost: money(estimate.cost_usd),
        input: fmt.number(estimate.input_tokens),
        output: fmt.number(estimate.output_tokens),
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
  return { hint, confirmBudget: (loss) => confirm(estimate, loss) }
}

type BudgetEstimate = Pick<CostEstimate, 'cost_usd' | 'exceeds_budget' | 'budget'>

/** Asks before a call whose estimate exceeds the project budget or that costs input (`loss`); true when it may start. */
export function useBudgetConfirm() {
  const { t } = useTranslation()
  const money = useMoney()
  return (estimate: BudgetEstimate, loss = '') => {
    // Already used up: the backend asks for its own confirmation, don't ask twice.
    const exceeds = estimate.exceeds_budget && estimate.budget.state !== 'exceeded'
    const params = {
      cost: money(estimate.cost_usd),
      spent: money(estimate.budget.spent_usd),
      limit: money(estimate.budget.limit_usd ?? 0),
    }
    return ask(exceeds ? t('costs.estimateConfirm', params) : '', loss)
  }
}

export function useActionLabel() {
  const { t } = useTranslation()
  return (key: string) => t(`costs.actions.${key}`, { defaultValue: key })
}

/** Readable name of a call profile; the empty one stands for calls from before it was recorded. */
export function useProfileLabel() {
  const { t } = useTranslation()
  return (key: string) => (key ? t(`costs.profiles.${key}`, { defaultValue: key }) : t('costs.noProfile'))
}
