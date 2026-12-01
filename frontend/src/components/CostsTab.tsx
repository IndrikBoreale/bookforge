import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type Budget, type ProjectUsage } from '../api'
import { ErrorMessage } from './ErrorMessage'
import { UsageTable } from './UsageTable'
import { useActionLabel, useMoney } from './useCosts'

/** Warning line for the project page when the budget is nearly or fully used up. */
export function BudgetBanner({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  const [budget, setBudget] = useState<Budget | null>(null)
  useEffect(() => {
    api
      .projectCosts(slug)
      .then((u) => setBudget(u.budget))
      .catch(() => setBudget(null))
  }, [slug])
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
  const [usage, setUsage] = useState<ProjectUsage | null>(null)
  const [limit, setLimit] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    api
      .projectCosts(slug)
      .then((u) => {
        setUsage(u)
        setLimit(u.budget.limit_usd != null ? String(u.budget.limit_usd) : '')
      })
      .catch(setError)
  }, [slug])

  async function saveBudget(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSaved(false)
    try {
      const value = limit.trim() ? Number(limit.replace(',', '.')) : null
      const budget = await api.setBudget(slug, value)
      setUsage((u) => (u ? { ...u, budget } : u))
      setSaved(true)
    } catch (err) {
      setError(err)
    }
  }

  if (!usage) return error ? <ErrorMessage error={error} /> : <p className="muted">…</p>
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
        <h3>{t('costs.budget')}</h3>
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
