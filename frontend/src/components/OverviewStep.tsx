import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import type { NextStep } from '../overviewApi'
import { stepUrl } from '../overviewSteps'

/** Something is broken, not just the next thing to do. */
const BROKEN = ['unreadable', 'original_unreadable', 'translation_failed']

/** What to do next: heading, one sentence, the only filled button of the page. `quiet`: a form that is
 * open on the page has that button. */
export default function OverviewStep({ project, step, quiet = false }: { project: Project; step: NextStep; quiet?: boolean }) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  // In a translation the draft of a chapter is its translation
  const translated = step.code === 'chapter_draft' && project.translation_of
  const closed = step.original?.opens === false
  const code = translated ? 'chapter_translation' : closed ? 'original_closed' : step.code
  const params = { number: step.chapter, count: step.count, original: step.original?.title, folder: step.original?.slug }

  return (
    <section className="overview-step" aria-labelledby="next-step">
      {step.code !== 'finished' && <p className="overview-eyebrow">{t('overview.next')}</p>}
      <h2 id="next-step">{t(`overview.step.${code}.title`, params)}</h2>
      <p className={step.report_unreadable || BROKEN.includes(step.code) ? 'warn' : undefined}>
        {step.report_unreadable ? t('overview.reportUnreadable') : t(`overview.step.${code}.text`, params)}
      </p>
      <div className="overview-actions">
        <Link to={stepUrl(step, project)} className={quiet ? 'button secondary' : 'button'}>
          {t(`overview.step.${code}.action`, params)}
        </Link>
        {step.by_hand != null && (
          <Link to={`${base}/chapters#new-chapter`}>
            {t(step.code === 'upload_script' ? 'overview.withoutScript' : 'overview.byHand', { number: step.by_hand })}
          </Link>
        )}
      </div>
    </section>
  )
}
