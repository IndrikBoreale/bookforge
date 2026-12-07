import { useTranslation } from 'react-i18next'
import type { ContextPart, ContextReport, ContextSection } from '../chaptersApi'
import { useFormat } from '../useFormat'
import '../styles/writingInsight.css'
import InfoTip from './ui/InfoTip'

const PARTS = ['system', 'chapter', 'task'] as const

type Props = {
  report: ContextReport
  exclude: ContextPart[]
  onExcludeChange: (exclude: ContextPart[]) => void
}

/** "What Claude sees": the draft prompt as a stacked bar and a list of its parts with tokens and cost. */
export default function ContextInspector({ report, exclude, onExcludeChange }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const total = report.sections.reduce((sum, s) => sum + s.tokens, 0) || 1
  const label = (s: ContextSection) => t(`writingInsight.sections.${s.key}`, { defaultValue: s.key })
  const share = (s: ContextSection) => fmt.percent(s.tokens / total)

  function toggle(key: ContextPart, include: boolean) {
    onExcludeChange(include ? exclude.filter((k) => k !== key) : [...exclude, key])
  }

  return (
    <details className="context-inspector">
      <summary>
        <span>
          {t('writingInsight.title')} <InfoTip text={t('writingInsight.tip')} />
        </span>
        <span className="muted">
          {t('writingInsight.summary', {
            tokens: fmt.number(report.tokens),
            cost: fmt.money(report.estimate.cost_usd),
          })}
        </span>
      </summary>
      <div className="context-bar" role="img" aria-label={t('writingInsight.barLabel')}>
        {report.sections.map((s, i) => (
          <span
            key={s.key}
            className={`context-seg part-${s.part}${s.excluded ? ' excluded' : ''}${i % 2 ? ' alt' : ''}`}
            style={{ flexGrow: Math.max(s.tokens, total / 200) }}
            title={`${label(s)}: ${fmt.number(s.tokens)} (${share(s)})`}
          />
        ))}
      </div>
      {PARTS.map((part) => {
        const items = report.sections.filter((s) => s.part === part)
        if (!items.length) return null
        return (
          <div key={part} className="context-group">
            <h4>
              <span className={`context-dot part-${part}`} aria-hidden />
              {t(`writingInsight.parts.${part}`)}
            </h4>
            <ul className="context-list">
              {items.map((s) => (
                <li key={s.key} className={s.excluded ? 'excluded' : undefined}>
                  <details>
                    <summary>
                      {s.excludable ? (
                        <input
                          type="checkbox"
                          checked={!s.excluded}
                          aria-label={t('writingInsight.include', { part: label(s) })}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => toggle(s.key as ContextPart, e.target.checked)}
                        />
                      ) : (
                        <span className="context-fixed" aria-hidden />
                      )}
                      <span className="context-name">{label(s)}</span>
                      <span className="muted num">{fmt.number(s.tokens)}</span>
                      <span className="muted num">{share(s)}</span>
                    </summary>
                    <pre className="context-preview">{s.preview}</pre>
                  </details>
                </li>
              ))}
            </ul>
          </div>
        )
      })}
      <p className="muted">
        {t('costs.estimate', {
          cost: fmt.money(report.estimate.cost_usd),
          input: fmt.number(report.estimate.input_tokens),
          output: fmt.number(report.estimate.output_tokens),
          batch: '',
        })}{' '}
        {t('writingInsight.cacheHint')}
      </p>
      {exclude.length > 0 && <p className="hint">{t('writingInsight.excludedHint', { count: exclude.length })}</p>}
    </details>
  )
}
