import { useContext, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { autofixApi, type IssueFix } from '../autofixApi'
import type { LogicIssue } from '../chaptersApi'
import { useAction, useApiData } from '../useApi'
import { useUnsavedInput } from '../useUnsavedInput'
import { ChapterContext } from './chapterContext'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import '../styles/autofix.css'

type Props = {
  slug: string
  issue: LogicIssue
  /** See `useUnsavedInput`. */
  scope?: string
  /** Another action runs or the editor has unsaved changes */
  disabled: boolean
  /** The fix was applied (or verified again): the chapter must be reloaded. `asked`: the author has agreed
   * to lose the plan input that the reopened chapter cannot keep. */
  onApplied: (asked: boolean) => unknown
  /** The issue is already fixed: shows the accepted fix and its verification only */
  readOnly?: boolean
}

type Key = 'propose' | 'accept' | 'reject' | 'verify'

/** Located edit proposal for one logic issue (M20): diff per passage, edit, accept, reject. */
export default function IssueFixCard({ slug, issue, scope, disabled, onApplied, readOnly = false }: Props) {
  const { t } = useTranslation()
  const { data: fix, setData, error: loadError } = useApiData(() => autofixApi.get(slug, issue.id), [slug, issue.id])
  const { run, busy, busyKey, error } = useAction<Key>()
  // Inside the chapter view its text is locked until the fixed one is shown
  const view = useContext(ChapterContext)
  const [instruction, setInstruction] = useState('')
  const [edited, setEdited] = useState<Record<string, string>>({})

  const show = (next: IssueFix | undefined) => {
    if (!next) return false
    setData(next)
    setEdited({})
    return true
  }
  const propose = async () => {
    if (show(await run(() => autofixApi.propose(slug, issue.id, instruction), 'propose'))) setInstruction('')
  }
  const accept = async (current: IssueFix) => {
    if (!view) return store(current, false)
    // A correction of other chapters only leaves the open one as it is
    const changesOpen = current.previews.some((preview) => preview.chapter === view.number)
    if (!changesOpen || view.confirmReopen()) await view.track(() => store(current, changesOpen), true)
  }
  const store = async (current: IssueFix, asked: boolean) => {
    const result = await run(() => autofixApi.accept(slug, current.id, edited), 'accept')
    if (result) {
      // Shows the verification; an unresolved finding stays open in the list (M20)
      setData(result)
      await onApplied(asked)
    } else void autofixApi.get(slug, issue.id).then((latest) => latest && setData(latest))
  }
  const reject = async (current: IssueFix) => show(await run(() => autofixApi.reject(slug, current.id), 'reject'))
  const verify = async (current: IssueFix) => {
    const result = await run(() => autofixApi.verify(slug, current.id), 'verify')
    if (result) {
      setData(result)
      onApplied(false) // An unresolved finding is open again
    }
  }

  const pending = !readOnly && fix && (fix.status === 'ready' || fix.status === 'needs_author')
  const verification = fix?.status === 'accepted' ? fix.verification : undefined
  // Not checked yet, or skipped on accept (budget used up, Claude failed)
  const unverified = fix?.status === 'accepted' && (!verification || verification.skipped)
  const off = disabled || busy

  // Accepting changes the chapter and has Claude check it, a proposal is written by Claude: neither may
  // start with "save and leave", so nothing stores this input. What was sent is not lost any more.
  const changed = pending && fix.edits.some((e) => (edited[e.passage_id] ?? e.replacement) !== e.replacement)
  useUnsavedInput({
    dirty: (!!changed && busyKey !== 'accept') || (!readOnly && !!instruction.trim() && busyKey !== 'propose'),
    onDiscard: () => {
      setEdited({})
      setInstruction('')
    },
    temporary: true,
    scope,
  })

  return (
    // The answer replaces the texts: what is typed until then would be lost
    <div className="stack fix-card" inert={busy}>
      {fix && (
        <div className="row">
          <span className={`badge fix-${fix.status}`}>{t(`autofix.status.${fix.status}`)}</span>
          {fix.status === 'stale' && <span className="muted">{t('autofix.staleHint')}</span>}
        </div>
      )}
      {verification && typeof verification.resolved === 'boolean' && (
        <div className="stack fix-verification">
          <div className="row">
            <span className={`badge ${verification.resolved ? 'fix-ready' : 'fix-stale'}`}>
              {t(verification.resolved ? 'autofix.verify.resolved' : 'autofix.verify.unresolved')}
            </span>
            {verification.note && <span className="muted">{verification.note}</span>}
          </div>
          {(verification.new_issues ?? []).length > 0 && (
            <p className="hint warn">{t('autofix.verify.newIssues', { n: verification.new_issues?.length })}</p>
          )}
        </div>
      )}
      {fix && unverified && (
        <div className="row fix-verification">
          <span className="muted">
            {t(verification?.skipped ? `autofix.verify.skipped.${verification.skipped}` : 'autofix.verify.missing')}
          </span>
          <button className="small secondary" disabled={off} onClick={() => void verify(fix)}>
            {busyKey === 'verify' ? t('autofix.verify.running') : t('autofix.verify.again')}
          </button>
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
                  onChange={(e) => setEdited((all) => ({ ...all, [preview.passage_id]: e.target.value }))}
                />
              )}
              {edit?.rationale && <p className="muted">{edit.rationale}</p>}
              {edit && text === undefined && (
                <button
                  className="small secondary"
                  disabled={off}
                  onClick={() => setEdited((all) => ({ ...all, [preview.passage_id]: edit.replacement }))}
                >
                  {t('autofix.editReplacement')}
                </button>
              )}
            </div>
          )
        })}
      {!readOnly && (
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
      )}
      <ErrorMessage error={[error, loadError]} />
    </div>
  )
}
