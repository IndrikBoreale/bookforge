import { useTranslation } from 'react-i18next'
import type { UsageRow } from '../costsApi'
import { useMoney } from './useCosts'
import { useFormat } from '../useFormat'

/** Share of the prompt read from the cache: cache reads of all input tokens, null without input. */
function cacheHitRate(row: UsageRow): number | null {
  const prompt = row.input_tokens + row.cache_read_tokens + row.cache_write_tokens
  return prompt > 0 ? row.cache_read_tokens / prompt : null
}

/** Token and cost breakdown; `label` turns a row key into display text. */
export function UsageTable({ rows, label }: { rows: UsageRow[]; label: (key: string) => string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = useMoney()
  const rateText = (rate: number | null) => (rate === null ? '–' : fmt.percent(rate))
  if (rows.length === 0) return <p className="muted">{t('costs.empty')}</p>
  return (
    <table className="table">
      <thead>
        <tr>
          <th />
          <th>{t('costs.calls')}</th>
          <th>{t('costs.input')}</th>
          <th>{t('costs.cacheRead')}</th>
          <th>{t('costs.cacheWrite')}</th>
          <th title={t('costs.cacheHitHint')}>{t('costs.cacheHit')}</th>
          <th>{t('costs.output')}</th>
          <th>{t('costs.cost')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key}>
            <td>{label(r.key)}</td>
            <td>{fmt.number(r.calls)}</td>
            <td>{fmt.number(r.input_tokens)}</td>
            <td>{fmt.number(r.cache_read_tokens)}</td>
            <td>{fmt.number(r.cache_write_tokens)}</td>
            <td>{rateText(cacheHitRate(r))}</td>
            <td>{fmt.number(r.output_tokens)}</td>
            <td>{money(r.cost_usd)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
