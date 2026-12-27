import { useTranslation } from 'react-i18next'
import type { UsageRow } from '../costsApi'
import { useMoney } from './useCosts'
import { useFormat } from '../useFormat'
import '../styles/costs.css'

/** Share of the prompt read from the cache: cache reads of all input tokens, null without input. */
function cacheHitRate(row: UsageRow): number | null {
  const prompt = row.input_tokens + row.cache_read_tokens + row.cache_write_tokens
  return prompt > 0 ? row.cache_read_tokens / prompt : null
}

type TableRow = UsageRow & { duration_ms?: number | null }

/**
 * Token and cost breakdown; `label` turns a row key into display text. Rows that carry a
 * `duration_ms` (usage by function) get a column for the typical time of a call.
 */
export function UsageTable({ rows, label }: { rows: TableRow[]; label: (key: string) => string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const money = useMoney()
  const rateText = (rate: number | null) => (rate === null ? '–' : fmt.percent(rate))
  const timed = rows.some((r) => r.duration_ms !== undefined)
  const time = (ms: number | null | undefined) => {
    if (ms == null) return '–'
    return ms < 60_000
      ? t('costs.seconds', { value: fmt.number(ms / 1000, ms < 10_000 ? 1 : 0) })
      : t('costs.minutes', { value: fmt.number(ms / 60_000, 1) })
  }
  if (rows.length === 0) return <p className="muted">{t('costs.empty')}</p>
  return (
    <div className="table-wrap">
      <table className="table usage-table">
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
            {timed && <th title={t('costs.durationHint')}>{t('costs.duration')}</th>}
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
              {timed && <td>{time(r.duration_ms)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
