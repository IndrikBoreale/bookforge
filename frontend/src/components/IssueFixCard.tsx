import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { autofixApi, type IssueFix } from '../autofixApi'
import type { LogicIssue } from '../chaptersApi'
import { useAction, useApiData } from '../useApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import '../styles/autofix.css'

type Props = {
  slug: string
  issue: LogicIssue
  /** Another action runs or the editor has unsaved changes */
  disabled: boolean
  /** The fix was applied: the chapter text changed */
  onApplied: () => void
}

type Key = 'propose' | 'accept' | 'reject'

/** Located edit proposal for one logic issue (M20): diff per passage, edit, accept, reject. */
export default function IssueFixCard({ slug, issue, disabled, onApplied }: Props) {
  const { t } = useTranslation()
  const { data: fix, setData, error: loadError } = useApiData(() => autofixApi.get(slug, issue.id), [slug, issue.id])
  const { run, busy, busyKey, error } = useAction<Key>()
  const [instruction, setInstruction] = useState('')
  const [edited, setEdited] = useState<Record<string, string>>({})

  const show = (next: IssueFix | undefined) => {
    if (!next) return
    setData(next)
    setEdited({})
  }
  const propose = async () => {
    show(await run(() => autofixApi.propose(slug, issue.id, instruction), 'propose'))
    setInstruction('')
  }
  const accept = async (current: IssueFix) => {
    const result = await run(() => autofixApi.accept(slug, current.id, edited), 'accept')
    if (result) {
      // Shows the verification; an unresolved finding stays open in the list (M20)
      setData(result)
      onApplied()
    } else void autofixApi.get(slug, issue.id).then((latest) => latest && setData(latest))
  }
  const reject = async (current: IssueFix) => show(await run(() => autofixApi.reject(slug, current.id), 'reject'))

  const pending = fix && (fix.status === 'ready' || fix.status === 'needs_author')
  const off = disabled || busy

  return (
    <div className="stack fix-card">
      {fix && (
        <div className="row">
          <span className={`badge fix-${fix.status}`}>{t(`autofix.status.${fix.status}`)}</span>
          {fix.status === 'stale' && <span className="muted">{t('autofix.staleHint')}</span>}
        </div>
      )}
      {fix?.status === 'accepted' && fix.verification && (
        <div className="stack fix-verification">
          <div className="row">
            <span className={`badge ${fix.verification.resolved ? 'fix-ready' : 'fix-stale'}`}>
              {t(fix.verification.resolved ? 'autofix.verify.resolved' : 'autofix.verify.unresolved')}
            </span>
            {fix.verification.note && <span className="muted">{fix.verification.note}</span>}
          </div>
          {(fix.verification.new_issues ?? []).length > 0 && (
            <p className="hint">{t('autofix.verify.newIssues', { n: fix.verification.new_issues?.length })}</p>
          )}
        </div>
      )}
      {pending && fix.question && <p className="fix-question">{fix.question}</p>}
      {pending &&
        fix.previews.map((preview) => {
          const edit = fix.edits.find((e) => e.passage_id === preview.passage_id)
          const text = edited[preview.passage_id]
          return (
            <div key={preview.passage_id} className="stack fix-edit">
              <div className="row spread">
                <strong>{t('autofix.inChapter', { number: preview.chapter })}</strong>
                <span className="muted">{t(`autofix.op.${preview.op}`)}</span>
              </div>
              {text === undefined ? (
                <DiffText segments={preview.segments} mode="inline" />
              ) : (
                <textarea
                  rows={5}
                  value={text}
                  onChange={(e) => setEdited({ ...edited, [preview.passage_id]: e.target.value })}
                />
              )}
              {edit?.rationale && <p className="muted">{edit.rationale}</p>}
              {edit && text === undefined && (
                <button
                  className="small secondary"
                  disabled={off}
                  onClick={() => setEdited({ ...edited, [preview.passage_id]: edit.replacement })}
                >
                  {t('autofix.editReplacement')}
                </button>
              )}
            </div>
          )
        })}
      <div className="row">
        {pending && fix.edits.length > 0 && (
          <button className="small" disabled={off} onClick={() => void accept(fix)}>
            {busyKey === 'accept' ? t('autofix.accepting') : t('autofix.accept')}
          </button>
        )}
        {pending && (
          <button className="small secondary" disabled={off} onClick={() => void reject(fix)}>
            {t('autofix.reject')}
          </button>
        )}
        <input
          className="fix-instruction"
          value={instruction}
          placeholder={t(pending ? 'autofix.instructionAgain' : 'autofix.instruction')}
          disabled={off}
          onChange={(e) => setInstruction(e.target.value)}
        />
        <button className="small secondary" disabled={off} onClick={() => void propose()}>
          {busyKey === 'propose' ? t('autofix.proposing') : t(fix ? 'autofix.proposeAgain' : 'autofix.propose')}
        </button>
      </div>
      <ErrorMessage error={[error, loadError]} />
    </div>
  )
}
