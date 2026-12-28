import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { costsApi, type ModelPrice, type Pricing } from '../costsApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { UsageTable } from '../components/UsageTable'
import { useActionLabel, useMoney, useProfileLabel } from '../components/useCosts'
import AiProfilesCard from '../components/AiProfilesCard'
import CalibrationNote from '../components/CalibrationNote'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import type { Page } from '../page'
import { Coins } from 'lucide-react'
import Intro from '../components/ui/Intro'

// The long-context tier (if any) is kept as it is; only the base prices are editable.
type PriceField = Exclude<keyof ModelPrice, 'long_context'>
const PRICE_FIELDS: { key: PriceField; label: string }[] = [
  { key: 'input', label: 'costs.input' },
  { key: 'output', label: 'costs.output' },
  { key: 'cache_read', label: 'costs.cacheRead' },
  { key: 'cache_write', label: 'costs.cacheWrite' },
  { key: 'cache_write_1h', label: 'costs.cacheWrite1h' },
]

// The base prices as one flat list, so an edit stands for one price of one model
const NEW_MODEL: ModelPrice = { input: 0, output: 0, cache_read: 0, cache_write: 0, cache_write_1h: 0, long_context: null }
const priceKey = (model: string, field: PriceField) => `${field} ${model}`
const toPrices = (models: Pricing['models']) =>
  Object.fromEntries(
    Object.entries(models).flatMap(([model, price]) => PRICE_FIELDS.map(({ key }) => [priceKey(model, key), price[key]])),
  )

export const page: Page = { path: '/costs', labelKey: 'costs.nav', descKey: 'costs.navDesc', icon: Coins, navOrder: 50 }

export default function CostsPage() {
  const { t } = useTranslation()
  const money = useMoney()
  const actionLabel = useActionLabel()
  const profileLabel = useProfileLabel()
  const insight = useApiData(() => costsApi.overallInsight(), [])
  const usageData = useApiData(() => costsApi.overallCosts(), [])
  const usage = usageData.data
  const pricingData = useApiData(() => costsApi.getPricing(), [])
  const pricing = pricingData.data
  // Prices fetched meanwhile keep what was typed
  const prices = useEdits<Record<string, number>>(toPrices(pricing?.models ?? {}))
  const models = [...new Set(Object.keys(prices.values).map((key) => key.slice(key.indexOf(' ') + 1)))]
  const discount = useEdits({ batch_discount: pricing?.batch_discount ?? 0 })
  const [newModel, setNewModel] = useState('')
  const { run, attempt, busy, error: actionError } = useAction()
  const error = [actionError, usageData.error, insight.error, pricingData.error]
  const [saved, setSaved] = useState(false)
  const [refreshed, setRefreshed] = useState<string[] | null>(null)

  function setPrice(model: string, key: PriceField, value: string) {
    setSaved(false)
    prices.edit({ [priceKey(model, key)]: Number(value) })
  }

  function addModel() {
    const name = newModel.trim()
    if (!name || models.includes(name)) return
    setSaved(false)
    prices.edit(toPrices({ [name]: NEW_MODEL }))
    setNewModel('')
  }

  function show(result: Pricing) {
    pricingData.setData(result)
    setRefreshed(null)
    setSaved(true)
  }

  async function store() {
    const toModel = (model: string) => {
      const typed = PRICE_FIELDS.map(({ key }) => [key, prices.values[priceKey(model, key)]])
      return [model, { ...(pricing?.models[model] ?? NEW_MODEL), ...Object.fromEntries(typed) }]
    }
    show(await costsApi.savePricing({ ...discount.values, models: Object.fromEntries(models.map(toModel)) }))
    prices.stored(prices.values)
    discount.stored(discount.values)
  }

  function discard() {
    prices.discard()
    discount.discard()
  }

  const dirty = prices.dirty || discount.dirty
  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard })

  async function reset() {
    show(await costsApi.resetPricing())
    discard()
  }

  async function refresh() {
    const result = await run(costsApi.refreshPricing)
    if (!result) return
    pricingData.setData(result.pricing)
    setSaved(false)
    setRefreshed(result.changed)
  }

  return (
    <main className="stack">
      <h2>{t('costs.overallHeading')}</h2>
      <ErrorMessage error={error} />
      {usage && (
        <section className="card stack">
          <Intro textKey="costs.intro" />
          <p>
            <strong>
              {t('costs.total')}: {money(usage.total.cost_usd)}
            </strong>
          </p>
          <h4>{t('costs.byProject')}</h4>
          <UsageTable rows={usage.by_project} label={(k) => k || t('costs.noProject')} />
          <h4>{t('costs.byAction')}</h4>
          <UsageTable rows={usage.by_action} label={actionLabel} />
          {insight.data && (
            <>
              <h4>{t('costs.byProfile')}</h4>
              <UsageTable rows={insight.data.by_profile} label={profileLabel} />
              <CalibrationNote calibration={insight.data.calibration} />
            </>
          )}
          <h4>{t('costs.byModel')}</h4>
          <UsageTable rows={usage.by_model} label={(k) => k} />
        </section>
      )}

      {pricing && (
        <section className="card stack">
          <h3>{t('costs.pricing')}</h3>
          <Intro textKey="costs.pricingIntro" />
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
                {models.map((model) => (
                  <tr key={model}>
                    <td>{model}</td>
                    {PRICE_FIELDS.map((f) => (
                      <td key={f.key} className="num">
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={prices.values[priceKey(model, f.key)]}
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
                value={discount.values.batch_discount}
                onChange={(e) => {
                  setSaved(false)
                  discount.edit({ batch_discount: Number(e.target.value) })
                }}
              />
            </label>
          </div>
          <div className="row">
            <button type="button" disabled={busy} onClick={() => void run(store)}>
              {t('common.save')}
            </button>
            <button type="button" className="secondary" disabled={busy} onClick={() => void run(reset)}>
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
            {saved && !dirty && <span className="muted">{t('common.saved')}</span>}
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

      <AiProfilesCard pricing={pricing} />
    </main>
  )
}
