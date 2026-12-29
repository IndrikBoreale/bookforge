import { useTranslation } from 'react-i18next'
import type { LogicIssue } from '../chaptersApi'
import IssueBadges from './IssueBadges'
import DecisionCard from './DecisionCard'
import IssueFixCard from './IssueFixCard'
import Intro from './ui/Intro'

type Props = {
  slug: string
  issues: LogicIssue[]
  /** Fixed by an accepted fix, the chapter not approved again yet: shown read-only (M20) */
  fixedIssues: LogicIssue[]
  fixParam: number | null
  busy: string | null
  hasDraft: boolean
  /** The editor has unsaved changes: located fixes would overwrite them */
  dirty: boolean
  /** The chapter is accepted: its text can be saved only after reopening it */
  locked: boolean
  /** `choice`: the resolution picked on the decision card (M26) */
  onFix: (issue: LogicIssue, choice?: string) => void
  /** The decision a fix was started with, until it has worked out. */
  decision: { issue: number; choice: string } | null
  onDismiss: (issue: LogicIssue) => void
  /** A located fix was applied (M20): the chapter must be reloaded */
  onFixed: (asked: boolean) => void
}

/** Logic issues from the whole-book check that concern this chapter, to fix or dismiss. */
export default function ChapterIssues({ slug, issues, fixedIssues, fixParam, busy, hasDraft, dirty, locked, onFix, decision, onDismiss, onFixed }: Props) {
  const { t } = useTranslation()
  return (
    <section className="stack issues-card">
      <h4>{t('chapter.issues')}</h4>
      <Intro textKey="chapter.issuesIntro" />
      {dirty && <p className="hint warn">{t(locked ? 'autofix.unsavedAccepted' : 'autofix.unsaved')}</p>}
      <ul className="issue-list">
        {issues.map((issue) => (
          <li key={issue.id} id={`issue-${issue.id}`} className={issue.id === fixParam ? 'highlight' : undefined}>
            <div className="row">
              <IssueBadges category={issue.category} severity={issue.severity} source={issue.source ?? 'review'} />
              {issue.chapters.length > 1 && (
                <span className="muted">{t('chapter.issueChapters', { numbers: issue.chapters.join(', ') })}</span>
              )}
            </div>
            {issue.quote && <blockquote>{issue.quote}</blockquote>}
            <p>{issue.explanation}</p>
            {issue.suggestion && (
              <p className="muted">
                {t('chapter.issueSuggestion')}: {issue.suggestion}
              </p>
            )}
            {issue.options.length > 0 && hasDraft && (
              <DecisionCard
                issueId={issue.id}
                options={issue.options}
                initial={decision?.issue === issue.id ? decision.choice : ''}
                disabled={!!busy}
                onDecide={(choice) => onFix(issue, choice)}
              />
            )}
            <div className="row">
              <button
                className={issue.options.length > 0 ? 'small secondary' : 'small'}
                disabled={!!busy || !hasDraft}
                onClick={() => onFix(issue)}
              >
                {t(issue.options.length > 0 ? 'clarify.fixWithSuggestion' : 'chapter.fixIssue')}
              </button>
              <button className="small secondary" disabled={!!busy} onClick={() => onDismiss(issue)}>
                {t('chapter.dismissIssue')}
              </button>
            </div>
            {hasDraft && <IssueFixCard slug={slug} issue={issue} disabled={!!busy || dirty} onApplied={onFixed} />}
          </li>
        ))}
      </ul>
      {fixedIssues.length > 0 && (
        <>
          <h4>{t('autofix.fixedIssues')}</h4>
          <ul className="issue-list fixed-issues">
            {fixedIssues.map((issue) => (
              <li key={issue.id} id={`issue-${issue.id}`}>
                <IssueBadges category={issue.category} severity={issue.severity} source={issue.source ?? 'review'} />
                {issue.quote && <blockquote>{issue.quote}</blockquote>}
                <p>{issue.explanation}</p>
                <IssueFixCard slug={slug} issue={issue} disabled={!!busy || dirty} onApplied={onFixed} readOnly />
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
