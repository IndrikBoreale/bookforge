import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { CHAPTER_WORKFLOW, type ChapterDetail } from '../chaptersApi'

type Props = {
  slug: string
  status: ChapterDetail['status']
  isTranslation: boolean
}

/** Back link, status badge and (for original projects) the workflow steps of a chapter. */
export default function ChapterHeader({ slug, status, isTranslation }: Props) {
  const { t } = useTranslation()
  const stepIndex = CHAPTER_WORKFLOW.indexOf(status)
  return (
    <>
      <div className="row chapter-head">
        <Link to={`/projects/${encodeURIComponent(slug)}/chapters`}>← {t('chapter.back')}</Link>
        <span className={`badge chapter-${status}`}>{t(`chapterStatus.${status}`)}</span>
      </div>
      {!isTranslation && (
        <ol className="workflow-steps">
          {CHAPTER_WORKFLOW.map((step, i) => (
            <li key={step} className={i < stepIndex ? 'done' : i === stepIndex ? 'current' : undefined}>
              {t(`workflow.${step}`)}
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
