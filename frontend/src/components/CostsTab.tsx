import { Coins } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { costsApi, type Budget } from '../costsApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import { UsageTable } from './UsageTable'
import { useActionLabel, useMoney, useProfileLabel } from './useCosts'
import CostOutlook from './CostOutlook'
import type { ProjectTab } from '../projectTab'
import Skeleton from './ui/Skeleton'
import InfoTip from './ui/InfoTip'
import Intro from './ui/Intro'

/** Warning line for the project page when the budget is nearly or fully used up. */
export function BudgetBanner({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  // Errors are ignored here: the banner simply stays hidden.
  const budget = useApiData(() => costsApi.projectCosts(slug), [slug]).data?.budget
  if (!budget || (budget.state !== 'warning' && budget.state !== 'exceeded')) return null
  const params = { spent: money(budget.spent_usd), limit: money(budget.limit_usd ?? 0) }
  return (
    <p className="hint warn" role="status">
      {t(budget.state === 'exceeded' ? 'costs.budgetExceeded' : 'costs.budgetWarning', params)}
    </p>
  )
}

const toLimit = ({ limit }: { limit: string }) => (limit.trim() ? Number(limit.replace(',', '.')) : null)

export default function CostsTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const money = useMoney()
  const actionLabel = useActionLabel()
  const profileLabel = useProfileLabel()
  const insight = useApiData(() => costsApi.projectInsight(slug), [slug])
  const { data: usage, setData: setUsage, error: loadError } = useApiData(() => costsApi.projectCosts(slug), [slug])
  const { values, dirty, edit, discard, stored } = useEdits({ limit: String(usage?.budget.limit_usd ?? '') }, toLimit)
  const form = useRef<HTMLFormElement>(null)
  const { run, attempt, busy, error } = useAction()
  const [saved, setSaved] = useState(false)

  async function store() {
    setSaved(false)
    const budget = await costsApi.setBudget(slug, toLimit(values))
    setUsage((u) => (u ? { ...u, budget } : u))
    stored(values)
    setSaved(true)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form })

  function saveBudget(e: FormEvent) {
    e.preventDefault()
    void run(store)
  }

  if (!usage) return loadError ? <ErrorMessage error={loadError} /> : <Skeleton />
  const { budget } = usage

  return (
    <div className="stack">
      <section className="card stack">
        <h3>{t('costs.heading')}</h3>
        <Intro textKey="costs.intro" />
        <p>
          <strong>
            {t('costs.total')}: {money(usage.total.cost_usd)}
          </strong>
        </p>
        <h4>{t('costs.byAction')}</h4>
        <UsageTable rows={usage.by_action} label={actionLabel} />
        {insight.data && (
          <>
            <h4>{t('costs.byProfile')}</h4>
            <UsageTable rows={insight.data.by_profile} label={profileLabel} />
          </>
        )}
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

      <ErrorMessage error={insight.error} />
      {insight.data && <CostOutlook insight={insight.data} />}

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
        <form ref={form} className="row" onSubmit={saveBudget}>
          <label>
            {t('costs.budgetLimit')}
            <input
              type="number"
              min="0"
              step="0.01"
              value={values.limit}
              onChange={(e) => {
                edit({ limit: e.target.value })
                setSaved(false)
              }}
            />
          </label>
          <button type="submit" disabled={busy}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="muted">{t('common.saved')}</span>}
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
    <p className="hint warn">
      {t(budget.state === 'exceeded' ? 'costs.budgetExceeded' : 'costs.budgetWarning', params)}
    </p>
  )
}

export const tab: ProjectTab = {
  path: 'costs',
  labelKey: 'costs.tab',
  descKey: 'costs.tabDesc',
  order: 120,
  area: null,
  icon: Coins,
  render: ({ slug }) => <CostsTab slug={slug} />,
}
