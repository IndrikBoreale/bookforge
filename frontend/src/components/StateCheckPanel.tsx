import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { autofixApi } from '../autofixApi'
import type { LogicIssue } from '../chaptersApi'
import { timelineApi, type StateCheckReport, type StateConflict } from '../timelineApi'
import { useAction } from '../useApi'
import { ask, useLoss } from '../useLoss'
import { ErrorMessage } from './ErrorMessage'
import IssueFixCard from './IssueFixCard'

/** Scope of the input for the fixes of one report (`useLoss`). */
const FIXES = 'state-check'

type Props = {
  slug: string
  number: number
  /** In the chapter view: located fixes of conflicts (M20). disabled while another action
   * runs or the editor has unsaved changes; onApplied reloads the chapter. */
  fix?: { disabled: boolean; onApplied: (asked: boolean) => unknown }
}

/** M12: checks a chapter against the recorded state as of the previous chapter. */
export default function StateCheckPanel({ slug, number, fix }: Props) {
  const { t } = useTranslation()
  const [report, setReport] = useState<StateCheckReport | null>(null)
  // Conflicts turned into issues, by their index in the report
  const [issues, setIssues] = useState<Record<number, LogicIssue>>({})
  const { run: act, busy, busyKey, error } = useAction<'check'>()
  const loss = useLoss()

  async function run() {
    // A new report has other conflicts, and the fixes of the old one go with it
    if (!ask(loss('replacesTool', FIXES))) return
    const result = await act(() => timelineApi.checkState(slug, number), 'check')
    if (result) {
      setReport(result)
      setIssues({})
    }
  }

  async function propose(index: number, conflict: StateConflict) {
    const issue = await act(async () => {
      const created = await autofixApi.fromConflict(slug, number, conflict)
      await autofixApi.propose(slug, created.id).catch(() => undefined) // The card shows "propose" again
      return created
    })
    if (issue) setIssues((current) => ({ ...current, [index]: issue }))
  }

  return (
    <div className="stack">
      <div className="row spread">
        <span className="muted">{t('timeline.checkIntro')}</span>
        <button className="small secondary" disabled={busy} onClick={() => void run()}>
          {busy ? t('common.working') : t('timeline.check')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {report &&
        (report.conflicts.length === 0 ? (
          <p className="good">{t('timeline.noConflicts')}</p>
        ) : (
          <ul className="issue-list" inert={busyKey === 'check'}>
            {report.conflicts.map((c, i) => (
              <li key={i} className={`issue severity-${c.severity}`}>
                <div className="issue-head">
                  <span className="badge">{t(`timeline.conflict.${c.category}`)}</span>
                  <span className="badge">{t(`severity.${c.severity}`)}</span>
                  <strong>{c.entity}</strong>
                </div>
                {c.quote && <blockquote>{c.quote}</blockquote>}
                <span>{c.explanation}</span>
                {c.suggestion && <span className="muted">→ {c.suggestion}</span>}
                {fix &&
                  (issues[i] ? (
                    <IssueFixCard slug={slug} issue={issues[i]} scope={FIXES} disabled={fix.disabled} onApplied={fix.onApplied} />
                  ) : (
                    <div className="row">
                      <button
                        className="small secondary"
                        disabled={busy || fix.disabled}
                        onClick={() => void propose(i, c)}
                      >
                        {t('autofix.proposeConflict')}
                      </button>
                    </div>
                  ))}
              </li>
            ))}
          </ul>
        ))}
    </div>
  )
}
