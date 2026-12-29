import { useTranslation } from 'react-i18next'
import type { ProjectInsight, Projection } from '../costsApi'
import CalibrationNote from './CalibrationNote'
import { useMoney, useProfileLabel } from './useCosts'
import Intro from './ui/Intro'

/** Projection to the end of the book and the notes on unusually expensive calls and an unread cache. */
export default function CostOutlook({ insight }: { insight: ProjectInsight }) {
  const { t } = useTranslation()
  const money = useMoney()
  const profileLabel = useProfileLabel()
  return (
    <section className="card stack">
      <h3>{t('costs.projection')}</h3>
      <ProjectionText projection={insight.projection} />
      <CalibrationNote calibration={insight.calibration} />
      {insight.unusual.length > 0 && (
        <>
          <h4>{t('costs.unusual')}</h4>
          <Intro textKey="costs.unusualIntro" />
          <ul>
            {insight.unusual.map((c) => (
              <li key={`${c.profile} ${c.created_at}`}>
                {t(c.chapter === null ? 'costs.unusualItem' : 'costs.unusualItemChapter', {
                  n: c.chapter,
                  function: profileLabel(c.profile),
                  cost: money(c.cost_usd),
                  usual: money(c.usual_usd),
                })}
                {c.variant && ` ${t('costs.unusualVariant', { name: c.variant })}`}
              </li>
            ))}
          </ul>
        </>
      )}
      {insight.unread.length > 0 && (
        <>
          <h4>{t('costs.unread')}</h4>
          <Intro textKey="costs.unreadIntro" />
          <ul>
            {insight.unread.map((c, i) => (
              <li key={i}>
                {t('costs.unreadItem', {
                  function: profileLabel(c.profile),
                  calls: c.calls,
                  cost: money(c.extra_usd),
                })}
                {c.variant && ` ${t('costs.unusualVariant', { name: c.variant })}`}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function ProjectionText({ projection }: { projection: Projection }) {
  const { t } = useTranslation()
  const money = useMoney()
  const { state } = projection
  if (state === 'no_outline') return <p className="muted">{t('costs.projectionNoOutline')}</p>
  if (state === 'complete') return <p className="muted">{t('costs.projectionComplete')}</p>
  if (state === 'too_few') {
    const values = { needed: projection.needed_chapters, basis: projection.basis_chapters }
    return <p className="muted">{t('costs.projectionTooFew', values)}</p>
  }
  return (
    <>
      <p>
        <strong>
          {t('costs.projectionRange', {
            low: money(projection.low_usd ?? 0),
            high: money(projection.high_usd ?? 0),
            totalLow: money(projection.total_low_usd ?? 0),
            totalHigh: money(projection.total_high_usd ?? 0),
          })}
        </strong>
      </p>
      <Intro textKey="costs.projectionBasis" params={{ basis: projection.basis_chapters, remaining: projection.remaining_chapters, perChapter: money(projection.per_chapter_usd ?? 0), }} />
      {projection.variant && <p className="muted">{t('costs.projectionVariant')}</p>}
    </>
  )
}
