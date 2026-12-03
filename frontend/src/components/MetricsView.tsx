import { useTranslation } from 'react-i18next'
import type { AggregatedMetrics, TextMetrics } from '../libraryApi'
import { useFormat } from '../useFormat'

type Props = { metrics: TextMetrics | AggregatedMetrics }

export default function MetricsView({ metrics }: Props) {
  const { t, i18n } = useTranslation()
  const fmt = useFormat()
  const histogram = 'sentence_length_histogram' in metrics ? metrics.sentence_length_histogram : null
  const histMax = histogram ? Math.max(1, ...Object.values(histogram)) : 1

  return (
    <div className="metrics">
      <dl>
        <dt>{t('metrics.words')}</dt>
        <dd>{fmt.number(metrics.word_count, 1)}</dd>
        <dt>{t('metrics.sentenceLength')}</dt>
        <dd>
          {t('metrics.sentenceLengthValue', {
            mean: fmt.number(metrics.sentence_length_mean, 1),
            median: fmt.number(metrics.sentence_length_median, 1),
            p90: fmt.number(metrics.sentence_length_p90, 1),
          })}
        </dd>
        <dt>{t('metrics.paragraphLength')}</dt>
        <dd>{fmt.number(metrics.paragraph_length_mean, 1)}</dd>
        <dt>{t('metrics.dialogue')}</dt>
        <dd>{fmt.percent(metrics.dialogue_ratio)}</dd>
        <dt>{t('metrics.variety')}</dt>
        <dd>{metrics.lexical_variety.toLocaleString(i18n.language, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</dd>
        <dt>{t('metrics.topWords')}</dt>
        <dd className="word-cloud">
          {metrics.top_words.slice(0, 15).map(([w]) => (
            <span key={w} className="badge">
              {w}
            </span>
          ))}
        </dd>
      </dl>
      {histogram && (
        <div className="histogram" aria-label={t('metrics.histogram')}>
          <p className="muted">{t('metrics.histogram')}</p>
          {Object.entries(histogram).map(([bucket, count]) => (
            <div key={bucket} className="hist-row">
              <span className="hist-label">{bucket}</span>
              <span className="hist-bar" style={{ width: `${(count / histMax) * 100}%` }} />
              <span className="hist-count">{count}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
