import { useTranslation } from 'react-i18next'
import type { BetaReport } from '../betaReadersApi'
import BetaEngagementChart from './BetaEngagementChart'

/** Overall report of the latest beta reading run (M21). */
export default function BetaReportView({ report }: { report: BetaReport }) {
  const { t, i18n } = useTranslation()
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })
  const stars = (n: number) => '★'.repeat(n) + '☆'.repeat(5 - n)

  return (
    <div className="stack beta-report">
      <h3>{t('betaReaders.report.heading')}</h3>
      <p className="muted">
        {t('betaReaders.report.meta', {
          date: date.format(new Date(report.created_at)),
          model: report.model,
          n: report.chapters.length,
        })}
      </p>
      <p className="hint">{t('betaReaders.report.comparable')}</p>

      <h4>{t('betaReaders.report.curve')}</h4>
      <BetaEngagementChart curves={report.curves} chapters={report.chapters} />

      <h4>{t('betaReaders.report.verdicts')}</h4>
      <ul className="beta-verdicts">
        {report.personas.map((v) => {
          const stop = report.curves.find((c) => c.persona_id === v.persona_id)
          return (
            <li key={v.persona_id}>
              <strong>{v.name}</strong> <span className="beta-stars" aria-label={String(v.stars)}>{stars(v.stars)}</span>
              <div className="beta-tags">
                <span className="badge">{t(v.would_recommend ? 'betaReaders.report.recommends' : 'betaReaders.report.notRecommends')}</span>
                <span className="badge">{t(v.would_buy_next ? 'betaReaders.report.buysNext' : 'betaReaders.report.notBuysNext')}</span>
                {stop?.stop_chapter != null && (
                  <span className="badge stop">{t('betaReaders.report.stopsAt', { chapter: stop.stop_chapter })}</span>
                )}
              </div>
              <p>{v.review}</p>
              {stop?.stop_quote && <blockquote>{stop.stop_quote}</blockquote>}
            </li>
          )
        })}
      </ul>

      {report.twists.length > 0 && (
        <>
          <h4>{t('betaReaders.report.twists')}</h4>
          <ul className="issue-list">
            {report.twists.map((tw, i) => (
              <li key={i}>
                <strong>{tw.reveal}</strong> ({t('betaReaders.report.chapter', { n: tw.chapter })}){' '}
                <span className={`badge twist-${tw.verdict}`}>
                  {tw.verdict === 'predicted' && tw.predicted_in != null
                    ? t('betaReaders.twist.predictedIn', { n: tw.predicted_in })
                    : t(`betaReaders.twist.${tw.verdict}`)}
                </span>
                <p className="muted">{tw.explanation}</p>
              </li>
            ))}
          </ul>
        </>
      )}

      {report.characters.length > 0 && (
        <>
          <h4>{t('betaReaders.report.characters')}</h4>
          <ul className="issue-list">
            {report.characters.map((c, i) => (
              <li key={i}>
                <strong>{c.name}</strong> <span className="badge">{t(`betaReaders.character.${c.verdict}`)}</span>
                {!c.consensus && <span className="badge">{t('betaReaders.report.dissent')}</span>}
                <p className="muted">{c.explanation}</p>
              </li>
            ))}
          </ul>
        </>
      )}

      {(report.ending.payoff || report.ending.open_questions.length > 0) && (
        <>
          <h4>{t('betaReaders.report.ending')}</h4>
          {report.ending.payoff && <p>{report.ending.payoff}</p>}
          {report.ending.open_questions.length > 0 && (
            <ul>
              {report.ending.open_questions.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          )}
        </>
      )}

      {report.top_findings.length > 0 && (
        <>
          <h4>{t('betaReaders.report.topFindings')}</h4>
          <ol className="issue-list beta-findings">
            {report.top_findings.map((f, i) => (
              <li key={i} className={f.category === 'highlight' ? 'good' : undefined}>
                <div className="beta-tags">
                  <span className="badge">{t('betaReaders.report.chapter', { n: f.chapter })}</span>
                  <span className="badge">{t(`betaReaders.category.${f.category}`)}</span>
                  <span className="badge">{t(`betaReaders.severity.${f.severity}`)}</span>
                  <span className="muted">{t('betaReaders.report.readers', { count: f.personas.length })}</span>
                </div>
                <blockquote>{f.quote}</blockquote>
                <p>{f.explanation}</p>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  )
}
