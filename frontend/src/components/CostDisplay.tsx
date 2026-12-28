import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { costsApi, type Budget } from '../costsApi'
import { useLiveCosts } from '../costUpdates'
import { seriesApi } from '../seriesApi'
import { useFormat } from '../useFormat'
import '../styles/costDisplay.css'

type Spent = { spent: number; limit?: number | null; state?: Budget['state'] }
type Scope = { labelKey: string; to: string; load: () => Promise<Spent> }

function scopeOf(project?: string, series?: string): Scope {
  if (project)
    return {
      labelKey: 'shell.cost.book',
      to: `/projects/${encodeURIComponent(project)}/costs`,
      load: async () => {
        const { budget } = await costsApi.projectCosts(project)
        return { spent: budget.spent_usd, limit: budget.limit_usd, state: budget.state }
      },
    }
  if (series)
    return {
      labelKey: 'shell.cost.series',
      to: `/series/${encodeURIComponent(series)}#costs`,
      load: async () => ({ spent: (await seriesApi.costs(series)).cost_usd }),
    }
  return {
    labelKey: 'shell.cost.all',
    to: '/costs',
    load: async () => ({ spent: (await costsApi.overallCosts()).total.cost_usd }),
  }
}

function CostBox({ labelKey, to, load }: Scope) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data } = useLiveCosts(load, [])
  const limit = data?.limit ?? null
  const amount = data ? fmt.money(data.spent) : '–'
  const ofBudget = limit === null ? '' : t('shell.cost.ofBudget', { limit: fmt.money(limit) })
  const label = `${t(labelKey)}: ${data ? amount : t('shell.cost.unknown')} ${ofBudget}`.trim()
  // A budget of 0 is used up from the start
  const share = data && limit !== null ? (limit > 0 ? Math.min(1, data.spent / limit) : 1) : 0
  return (
    <Link to={to} className="cost-display" aria-label={label} title={label}>
      <span className="side-label">{t(labelKey)}</span>
      <span className="side-label">
        <strong>{amount}</strong> {ofBudget}
      </span>
      <strong className="cost-narrow">{data ? fmt.moneyShort(data.spent) : amount}</strong>
      {limit !== null && (
        <span className={`meter side-label ${data?.state ?? ''}`}>
          <span style={{ width: `${share * 100}%` }} />
        </span>
      )}
    </Link>
  )
}

/** M33: what the open book, the open series or all books have cost so far, in the sidebar. */
export default function CostDisplay({ project, series }: { project?: string; series?: string }) {
  const scope = scopeOf(project, series)
  // The key keeps the amount of one book from standing under the name of another
  return <CostBox key={scope.to} {...scope} />
}
