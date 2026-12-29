import { useTranslation } from 'react-i18next'
import { type Issue } from '../checksApi'
import CheckPanel from './CheckPanel'
import StateCheckPanel from './StateCheckPanel'
import VoiceCheck from './VoiceCheck'
import { ErrorMessage } from './ErrorMessage'
import type { useChapterCheck } from './useChapterCheck'

type Props = {
  slug: string
  number: number
  content: string
  locked: boolean
  isTranslation: boolean
  busy: string | null
  approving: boolean
  check: ReturnType<typeof useChapterCheck>
  onShow: (offset: number, length: number) => void
  /** The editor has unsaved changes: located fixes would overwrite them */
  dirty: boolean
  /** A located fix of a state conflict was applied (M20): the chapter must be reloaded */
  onFixed: (asked: boolean) => void
}

/** Per-chapter checks (M4) plus the character state check (M12) for chapters after the first and the dialogue check. */
export default function ChapterCheckSection({ slug, number, content, locked, isTranslation, busy, approving, check, onShow, dirty, onFixed }: Props) {
  const { t } = useTranslation()
  const { report, checkError, stale, runCheck, applyReplacement, ignoreIssue, addWord } = check
  return (
    <div className="stack">
      {!report && <p className="muted">{t('check.intro')}</p>}
      <div className="row">
        <button className="small secondary" disabled={!!busy} onClick={() => void runCheck()}>
          {busy === 'check' ? t('check.running') : report ? t('check.again') : t('check.run')}
        </button>
      </div>
      {report && (
        <CheckPanel
          report={report}
          content={content}
          stale={stale}
          locked={locked}
          frozen={approving}
          onShow={(issue: Issue) => onShow(issue.offset, issue.length)}
          onApply={applyReplacement}
          onIgnore={(i) => void ignoreIssue(i)}
          onAddWord={(i) => void addWord(i)}
        />
      )}
      <ErrorMessage error={checkError} />
      {!isTranslation && number > 1 && <StateCheckPanel slug={slug} number={number} fix={{ disabled: !!busy || dirty, onApplied: onFixed }} />}
      {!isTranslation && <VoiceCheck />}
    </div>
  )
}
