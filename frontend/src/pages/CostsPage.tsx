import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { costsApi, type ModelPrice, type Pricing } from '../costsApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { UsageTable } from '../components/UsageTable'
import { useActionLabel, useMoney } from '../components/useCosts'
import { useAction, useApiData } from '../useApi'
import type { Page } from '../page'
import { Coins } from 'lucide-react'

// The long-context tier (if any) is kept as it is; only the base prices are editable.
type PriceField = Exclude<keyof ModelPrice, 'long_context'>
const PRICE_FIELDS: { key: PriceField; label: string }[] = [
  { key: 'input', label: 'costs.input' },
  { key: 'output', label: 'costs.output' },
  { key: 'cache_read', label: 'costs.cacheRead' },
  { key: 'cache_write', label: 'costs.cacheWrite' },
  { key: 'cache_write_1h', label: 'costs.cacheWrite1h' },
]

export const page: Page = { path: '/costs', labelKey: 'costs.nav', descKey: 'costs.navDesc', icon: Coins, navOrder: 50 }

export default function CostsPage() {
  const { t } = useTranslation()
  const money = useMoney()
  const actionLabel = useActionLabel()
  const usageData = useApiData(() => costsApi.overallCosts(), [])
  const usage = usageData.data
  const pricingData = useApiData(() => costsApi.getPricing(), [])
  const pricing = pricingData.data
  const setPricing = pricingData.setData
  const [newModel, setNewModel] = useState('')
  const { run, busy, error: actionError } = useAction()
  const error = [actionError, usageData.error, pricingData.error]
  const [saved, setSaved] = useState(false)
  const [refreshed, setRefreshed] = useState<string[] | null>(null)

  function setPrice(model: string, key: PriceField, value: string) {
    if (!pricing) return
    setSaved(false)
    setPricing({
      ...pricing,
      models: { ...pricing.models, [model]: { ...pricing.models[model], [key]: Number(value) } },
    })
  }

  function addModel() {
    const name = newModel.trim()
    if (!pricing || !name || pricing.models[name]) return
    setPricing({
      ...pricing,
      models: { ...pricing.models, [name]: { input: 0, output: 0, cache_read: 0, cache_write: 0, cache_write_1h: 0, long_context: null } },
    })
    setNewModel('')
  }

  async function save(action: () => Promise<Pricing>) {
    const result = await run(action)
    if (!result) return
    setPricing(result)
    setRefreshed(null)
    setSaved(true)
  }

  async function refresh() {
    const result = await run(costsApi.refreshPricing)
    if (!result) return
    setPricing(result.pricing)
    setSaved(false)
    setRefreshed(result.changed)
  }

  return (
    <main className="stack">
      <h2>{t('costs.overallHeading')}</h2>
      <ErrorMessage error={error} />
      {usage && (
        <section className="card stack">
          <p className="muted">{t('costs.intro')}</p>
          <p>
            <strong>
              {t('costs.total')}: {money(usage.total.cost_usd)}
            </strong>
          </p>
          <h4>{t('costs.byProject')}</h4>
          <UsageTable rows={usage.by_project} label={(k) => k || t('costs.noProject')} />
          <h4>{t('costs.byAction')}</h4>
          <UsageTable rows={usage.by_action} label={actionLabel} />
          <h4>{t('costs.byModel')}</h4>
          <UsageTable rows={usage.by_model} label={(k) => k} />
        </section>
      )}

      {pricing && (
        <section className="card stack">
          <h3>{t('costs.pricing')}</h3>
          <p className="muted">{t('costs.pricingIntro')}</p>
          <div className="table-wrap">
            <table className="table compact price-table">
              <thead>
                <tr>
                  <th>{t('costs.model')}</th>
                  {PRICE_FIELDS.map((f) => (
                    <th key={f.key} className="num">{t(f.label)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Object.entries(pricing.models).map(([model, price]) => (
                  <tr key={model}>
                    <td>{model}</td>
                    {PRICE_FIELDS.map((f) => (
                      <td key={f.key} className="num">
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={price[f.key]}
                          onChange={(e) => setPrice(model, f.key, e.target.value)}
                          aria-label={`${model} ${t(f.label)}`}
                        />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="row">
            <label>
              {t('costs.model')}
              <input value={newModel} onChange={(e) => setNewModel(e.target.value)} />
            </label>
            <button type="button" className="secondary" onClick={addModel}>
              {t('costs.addModel')}
            </button>
            <label>
              {t('costs.batchDiscount')}
              <input
                type="number"
                min="0"
                max="1"
                step="0.05"
                value={pricing.batch_discount}
                onChange={(e) => {
                  setSaved(false)
                  setPricing({ ...pricing, batch_discount: Number(e.target.value) })
                }}
              />
            </label>
          </div>
          <div className="row">
            <button type="button" onClick={() => void save(() => costsApi.savePricing(pricing))}>
              {t('common.save')}
            </button>
            <button type="button" className="secondary" onClick={() => void save(costsApi.resetPricing)}>
              {t('costs.resetPricing')}
            </button>
            <button
              type="button"
              className="secondary"
              title={t('costs.refreshHint')}
              disabled={busy}
              onClick={() => void refresh()}
            >
              {t('costs.refreshPricing')}
            </button>
            {saved && <span className="muted">{t('common.saved')}</span>}
            {refreshed && (
              <span className="muted">
                {refreshed.length
                  ? t('costs.refreshed', { count: refreshed.length, models: refreshed.join(', ') })
                  : t('costs.upToDate')}
              </span>
            )}
          </div>
        </section>
      )}
    </main>
  )
}
