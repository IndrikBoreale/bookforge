import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import Collapsible from './ui/Collapsible'
import InputScope from './ui/InputScope'
import { PLAN, PLAN_ENTRY, type ScenePlan } from './useScenePlan'

type Props = {
  number: number
  title: string
  isTranslation: boolean
  plan: ScenePlan
  /** Briefing, plan fields and clarifying questions */
  children: ReactNode
}

/** One card above the editor for everything that leads to the draft. Once the plan is approved it is
 * closed and opens from the tool rail; it stays mounted, so what is typed in it is kept. */
export default function ChapterPlanCard({ number, title, isTranslation, plan, children }: Props) {
  const { t } = useTranslation()
  const { key } = useLocation()
  const card = useRef<HTMLDivElement | null>(null)
  const { approved, open } = plan
  const link = plan.requested ? key : null

  // Opened from further down the page: the author must see that something happened. Only then, or when
  // a new link asks for it: opening a tool replaces the link and must not move the page.
  const shown = !approved || open
  const seen = useRef<{ shown: boolean; link: string | null }>({ shown, link: null })
  useEffect(() => {
    const before = seen.current
    seen.current = { shown, link }
    if (!approved || !open || !card.current) return
    if (before.shown && (!link || link === before.link)) return
    const { top } = card.current.getBoundingClientRect()
    if (top < 0 || top > window.innerHeight) card.current.scrollIntoView({ block: 'start' })
  }, [approved, open, shown, link])

  // An approved plan is never folded, but the author may have folded the card of a planned chapter, which
  // is remembered. A plan that can be edited again stays unfolded all the same, with what is typed in it.
  const [held, setHeld] = useState(false)
  const wasApproved = useRef(approved)
  useLayoutEffect(() => {
    const reopened = wasApproved.current && !approved
    wasApproved.current = approved
    if (reopened && card.current?.querySelector('.collapsible-toggle')?.getAttribute('aria-expanded') === 'false') setHeld(true)
  }, [approved])

  return (
    <div ref={card} id={PLAN} className="chapter-plan" hidden={approved && !open}>
      <Collapsible
        id={`chapter-plan-${isTranslation ? 'translation' : 'open'}`}
        title={t(isTranslation ? 'workspace.plan.titleTranslation' : 'workspace.plan.title', { number })}
        defaultOpen
        onClose={
          approved
            ? () => {
                plan.toggle(false)
                document.getElementById(PLAN_ENTRY)?.focus()
              }
            : held
              ? () => setHeld(false)
              : undefined
        }
        actions={
          <span className="chapter-plan-meta">
            {title && <span className="chapter-plan-name">{title}</span>}
            {approved && <span className="badge chapter-plan_approved">{t('workspace.plan.approved')}</span>}
            {/* Only shown while the card is folded (chapterWorkspace.css) */}
            {plan.unsaved && <span className="badge warn chapter-plan-unsaved">{t('workspace.rail.unsaved')}</span>}
          </span>
        }
      >
        <InputScope onChange={plan.setUnsaved}>{children}</InputScope>
      </Collapsible>
    </div>
  )
}
