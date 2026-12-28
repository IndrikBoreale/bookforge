import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { CheckReport, Issue, IssueKind } from '../checksApi'

const KIND_ORDER: IssueKind[] = [
  'spelling',
  'grammar',
  'name',
  'forbidden_word',
  'sentence_length',
  'typography',
  'style',
]

type Props = {
  report: CheckReport
  content: string
  stale: boolean
  locked: boolean
  /** The approval runs: no replacement until it is done */
  frozen: boolean
  onShow: (issue: Issue) => void
  onApply: (issue: Issue, replacement: string) => void
  onIgnore: (issue: Issue) => void
  onAddWord: (issue: Issue) => void
}

function snippet(content: string, issue: Issue) {
  const start = Math.max(0, issue.offset - 40)
  const end = Math.min(content.length, issue.offset + issue.length + 40)
  const before = content.slice(start, issue.offset).replace(/\s+/g, ' ')
  const match = content.slice(issue.offset, issue.offset + issue.length)
  const after = content.slice(issue.offset + issue.length, end).replace(/\s+/g, ' ')
  return { before: (start > 0 ? '…' : '') + before, match, after: after + (end < content.length ? '…' : '') }
}

export default function CheckPanel({ report, content, stale, locked, frozen, onShow, onApply, onIgnore, onAddWord }: Props) {
  const { t } = useTranslation()
  const [filter, setFilter] = useState<IssueKind | 'all'>('all')
  const visible = report.issues.filter((i) => filter === 'all' || i.kind === filter)
  const kinds = KIND_ORDER.filter((k) => report.counts[k])

  return (
    <div className="check-panel stack">
      {report.languagetool === 'unavailable' && <p className="hint warn">{t('check.ltUnavailable')}</p>}
      {stale && <p className="hint warn">{t('check.stale')}</p>}
      {report.issues.length === 0 ? (
        <p className="good">{t('check.noIssues')}</p>
      ) : (
        <>
          <div className="chips">
            <button className={filter === 'all' ? 'chip active' : 'chip'} onClick={() => setFilter('all')}>
              {t('check.all', { n: report.issues.length })}
            </button>
            {kinds.map((k) => (
              <button key={k} className={filter === k ? 'chip active' : 'chip'} onClick={() => setFilter(k)}>
                {t(`issueKind.${k}`)} ({report.counts[k]})
              </button>
            ))}
          </div>
          <ul className="issue-list">
            {visible.map((issue) => {
              const s = snippet(content, issue)
              const message = issue.message_key
                ? t(issue.message_key, issue.message_params as Record<string, string>)
                : issue.message
              return (
                <li key={`${issue.offset}-${issue.rule_id}`} className={`issue issue-${issue.kind}`}>
                  <div className="issue-head">
                    <span className="badge">{t(`issueKind.${issue.kind}`)}</span>
                    <span>{message}</span>
                  </div>
                  <button className="issue-context link" disabled={stale} onClick={() => onShow(issue)} title={t('check.show')}>
                    {s.before}
                    <mark>{s.match}</mark>
                    {s.after}
                  </button>
                  {!locked && !stale && (
                    <div className="row">
                      {issue.replacements.map((r) => (
                        <button key={r} className="small" disabled={frozen} onClick={() => onApply(issue, r)}>
                          {r === ' ' ? t('check.singleSpace') : r}
                        </button>
                      ))}
                      {(issue.kind === 'spelling' || issue.kind === 'name') && (
                        <button className="small secondary" onClick={() => onAddWord(issue)}>
                          {t('check.addWord')}
                        </button>
                      )}
                      <button className="small secondary" onClick={() => onIgnore(issue)}>
                        {t('check.ignore')}
                      </button>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}
