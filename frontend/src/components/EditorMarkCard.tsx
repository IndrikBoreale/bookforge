import { useTranslation } from 'react-i18next'
import type { LogicIssue } from '../chaptersApi'
import type { Issue } from '../checksApi'
import type { EditorMark } from './editorMarks'

export type MarkActions = {
  /** Replacements only while the check matches the text (offsets are exact) */
  canReplace: boolean
  disabled: boolean
  onApply: (issue: Issue, replacement: string) => void
  onIgnore: (issue: Issue) => void
  onAddWord: (issue: Issue) => void
  onFix: (issue: LogicIssue) => void
  onDismiss: (issue: LogicIssue) => void
}

/** M28: what a finding at the cursor says and what can be done with it, next to the passage. */
export default function EditorMarkCard({ mark, actions }: { mark: EditorMark; actions: MarkActions }) {
  const { t } = useTranslation()
  if (mark.source === 'logic') {
    const issue = mark.issue
    return (
      <div className="stack">
        <div className="row">
          <span className="badge mark-badge mark-logic">{t('editorInsight.logic')}</span>
          <span className="badge">{t(`severity.${issue.severity}`)}</span>
        </div>
        <p>{issue.explanation}</p>
        {issue.suggestion && <p className="muted">{t('chapter.issueSuggestion')}: {issue.suggestion}</p>}
        <div className="row">
          <button className="small" disabled={actions.disabled} onClick={() => actions.onFix(issue)}>
            {t('chapter.fixIssue')}
          </button>
          <button className="small secondary" disabled={actions.disabled} onClick={() => actions.onDismiss(issue)}>
            {t('chapter.dismissIssue')}
          </button>
        </div>
      </div>
    )
  }
  const issue = mark.issue
  const message = issue.message_key ? t(issue.message_key, issue.message_params as Record<string, string>) : issue.message
  return (
    <div className="stack">
      <div className="row">
        <span className={`badge mark-badge mark-${issue.kind}`}>{t(`issueKind.${issue.kind}`)}</span>
      </div>
      <p>{message}</p>
      <div className="row">
        {actions.canReplace &&
          issue.replacements.slice(0, 4).map((r) => (
            <button key={r} className="small" disabled={actions.disabled} onClick={() => actions.onApply(issue, r)}>
              {r === ' ' ? t('check.singleSpace') : r}
            </button>
          ))}
        {(issue.kind === 'spelling' || issue.kind === 'name') && (
          <button className="small secondary" disabled={actions.disabled} onClick={() => actions.onAddWord(issue)}>
            {t('check.addWord')}
          </button>
        )}
        <button className="small secondary" disabled={actions.disabled} onClick={() => actions.onIgnore(issue)}>
          {t('check.ignore')}
        </button>
      </div>
    </div>
  )
}
