import { useTranslation } from 'react-i18next'
import type { LogicIssue } from '../chaptersApi'
import IssueFixCard from './IssueFixCard'

type Props = {
  slug: string
  issues: LogicIssue[]
  fixParam: number | null
  busy: string | null
  hasDraft: boolean
  /** The editor has unsaved changes: located fixes would overwrite them */
  dirty: boolean
  onFix: (issue: LogicIssue) => void
  onDismiss: (issue: LogicIssue) => void
  /** A located fix was applied (M20): the chapter must be reloaded */
  onFixed: () => void
}

/** Logic issues from the whole-book check that concern this chapter, to fix or dismiss. */
export default function ChapterIssues({ slug, issues, fixParam, busy, hasDraft, dirty, onFix, onDismiss, onFixed }: Props) {
  const { t } = useTranslation()
  return (
    <section className="card stack issues-card">
      <h3>{t('chapter.issues')}</h3>
      <p className="muted">{t('chapter.issuesIntro')}</p>
      <p className="muted">{t('autofix.intro')}</p>
      {dirty && <p className="hint">{t('autofix.unsaved')}</p>}
      <ul className="issue-list">
        {issues.map((issue) => (
          <li key={issue.id} id={`issue-${issue.id}`} className={issue.id === fixParam ? 'highlight' : undefined}>
            <div className="row">
              <span className="badge">{t(`findingCategory.${issue.category}`, { defaultValue: issue.category })}</span>
              <span className={`badge severity-${issue.severity}`}>{t(`severity.${issue.severity}`, { defaultValue: issue.severity })}</span>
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
            <div className="row">
              <button className="small" disabled={!!busy || !hasDraft} onClick={() => onFix(issue)}>
                {t('chapter.fixIssue')}
              </button>
              <button className="small secondary" disabled={!!busy} onClick={() => onDismiss(issue)}>
                {t('chapter.dismissIssue')}
              </button>
            </div>
            {hasDraft && <IssueFixCard slug={slug} issue={issue} disabled={!!busy || dirty} onApplied={onFixed} />}
          </li>
        ))}
      </ul>
    </section>
  )
}
