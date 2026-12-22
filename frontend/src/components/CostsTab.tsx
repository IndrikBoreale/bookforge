import { Coins } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { costsApi, type Budget } from '../costsApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { UsageTable } from './UsageTable'
import { useActionLabel, useMoney } from './useCosts'
import type { ProjectTab } from '../projectTab'
import Skeleton from './ui/Skeleton'
import InfoTip from './ui/InfoTip'

/** Warning line for the project page when the budget is nearly or fully used up. */
export function BudgetBanner({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  // Errors are ignored here: the banner simply stays hidden.
  const budget = useApiData(() => costsApi.projectCosts(slug), [slug]).data?.budget
  if (!budget || (budget.state !== 'warning' && budget.state !== 'exceeded')) return null
  const params = { spent: money(budget.spent_usd), limit: money(budget.limit_usd ?? 0) }
  return (
    <p className="hint" role="status">
      {t(budget.state === 'exceeded' ? 'costs.budgetExceeded' : 'costs.budgetWarning', params)}
    </p>
  )
}

export default function CostsTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  const actionLabel = useActionLabel()
  const { data: usage, setData: setUsage, error: loadError } = useApiData(() => costsApi.projectCosts(slug), [slug])
  // Unsaved input; null shows the saved limit.
  const [edited, setLimit] = useState<string | null>(null)
  const savedLimit = usage?.budget.limit_usd
  const limit = edited ?? (savedLimit != null ? String(savedLimit) : '')
  const { run, error } = useAction()
  const [saved, setSaved] = useState(false)

  async function saveBudget(e: FormEvent) {
    e.preventDefault()
    setSaved(false)
    const value = limit.trim() ? Number(limit.replace(',', '.')) : null
    const budget = await run(() => costsApi.setBudget(slug, value))
    if (!budget) return
    setUsage((u) => (u ? { ...u, budget } : u))
    setLimit(null)
    setSaved(true)
  }

  if (!usage) return loadError ? <ErrorMessage error={loadError} /> : <Skeleton />
  const { budget } = usage

  return (
    <div className="stack">
      <section className="card stack">
        <h3>{t('costs.heading')}</h3>
        <p className="muted">{t('costs.intro')}</p>
        <p>
          <strong>
            {t('costs.total')}: {money(usage.total.cost_usd)}
          </strong>
        </p>
        <h4>{t('costs.byAction')}</h4>
        <UsageTable rows={usage.by_action} label={actionLabel} />
        {usage.variants.length > 0 && (
          <>
            <h4>{t('variants.costs')}</h4>
            <p className="muted">{t('variants.costsIntro')}</p>
            <UsageTable rows={usage.variants} label={(k) => k} />
          </>
        )}
        <h4>{t('costs.byModel')}</h4>
        <UsageTable rows={usage.by_model} label={(k) => k} />
      </section>

      <section className="card stack">
        <h3>{t('costs.byChapter')}</h3>
        {usage.chapters.length === 0 && <p className="muted">{t('costs.empty')}</p>}
        {usage.chapters.map((c) => (
          <details key={c.chapter}>
            <summary>
              {t('costs.chapter', { n: c.chapter })}: {money(c.cost_usd)}
            </summary>
            <UsageTable rows={c.by_action} label={actionLabel} />
          </details>
        ))}
      </section>

      <section className="card stack">
        <h3>
          {t('costs.budget')} <InfoTip text={t('costs.budgetTip')} />
        </h3>
        <p className="muted">{t('costs.budgetIntro')}</p>
        <p>
          {budget.limit_usd == null
            ? t('costs.budgetNone')
            : t('costs.budgetState', {
                spent: money(budget.spent_usd),
                limit: money(budget.limit_usd),
              })}
        </p>
        <BudgetState budget={budget} />
        <form className="row" onSubmit={saveBudget}>
          <label>
            {t('costs.budgetLimit')}
            <input
              type="number"
              min="0"
              step="0.01"
              value={limit}
              onChange={(e) => {
                setLimit(e.target.value)
                setSaved(false)
              }}
            />
          </label>
          <button type="submit">{t('common.save')}</button>
          {saved && <span className="muted">{t('common.saved')}</span>}
        </form>
        <ErrorMessage error={error} />
      </section>
    </div>
  )
}

function BudgetState({ budget }: { budget: Budget }) {
  const { t } = useTranslation()
  const money = useMoney()
  if (budget.state !== 'warning' && budget.state !== 'exceeded') return null
  const params = { spent: money(budget.spent_usd), limit: money(budget.limit_usd ?? 0) }
  return (
    <p className="hint">
      {t(budget.state === 'exceeded' ? 'costs.budgetExceeded' : 'costs.budgetWarning', params)}
    </p>
  )
}

export const tab: ProjectTab = {
  path: 'costs',
  labelKey: 'costs.tab',
  descKey: 'costs.tabDesc',
  order: 100,
  group: 'meta',
  icon: Coins,
  render: ({ slug }) => <CostsTab slug={slug} />,
}
