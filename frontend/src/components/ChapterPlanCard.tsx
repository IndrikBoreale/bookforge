import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import Collapsible from './ui/Collapsible'

type Props = {
  number: number
  title: string
  isTranslation: boolean
  /** The plan is approved (badge in the header) */
  approved: boolean
  /** The chapter has text: the card starts folded. Until then the clarifying questions are still due. */
  written: boolean
  /** Briefing, plan fields and clarifying questions */
  children: ReactNode
}

/** One card above the editor for everything that leads to the draft; folds once the approved plan is written. */
export default function ChapterPlanCard({ number, title, isTranslation, approved, written, children }: Props) {
  const { t } = useTranslation()
  return (
    <div className="chapter-plan">
      <Collapsible
        // Folded or open is remembered separately before and after the first draft
        id={`chapter-plan-${isTranslation ? 'translation' : written ? 'written' : 'open'}`}
        title={t(isTranslation ? 'workspace.plan.titleTranslation' : 'workspace.plan.title', { number })}
        defaultOpen={isTranslation || !written}
        actions={
          <span className="chapter-plan-meta">
            {title && <span className="chapter-plan-name">{title}</span>}
            {approved && !isTranslation && <span className="badge chapter-plan_approved">{t('workspace.plan.approved')}</span>}
          </span>
        }
      >
        {children}
      </Collapsible>
    </div>
  )
}
