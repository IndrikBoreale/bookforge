import { Maximize2 } from 'lucide-react'
import { useEffect, useMemo, useState, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import type { ChapterDetail, ContextPart, LogicIssue } from '../chaptersApi'
import ContextInspector from './ContextInspector'
import EditorMarkCard, { type MarkActions } from './EditorMarkCard'
import EditorOverlay from './EditorOverlay'
import FocusBar from './FocusBar'
import { editorMarks } from './editorMarks'
import StyleDriftPanel from './StyleDriftPanel'
import { useStyleDrift } from './useStyleDrift'
import type { useChapterCheck } from './useChapterCheck'
import DraftProgress from './DraftProgress'
import type { DraftProgressState } from './useDraftProgress'
import { useDraftContext } from './useDraftContext'
import { useBudgetConfirm } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import PassageRewrite from './PassageRewrite'
import { selectInEditor } from './editorSelection'
import InfoTip from './ui/InfoTip'

type Props = {
  slug: string
  number: number
  chapter: ChapterDetail
  editorRef: RefObject<HTMLTextAreaElement | null>
  content: string
  setContent: (content: string) => void
  streamText: string | null
  progress: DraftProgressState
  target: number
  expandTarget: number
  hasDraft: boolean
  locked: boolean
  isTranslation: boolean
  autopilotRunning: boolean
  dirtyContent: boolean
  busy: string | null
  notice: string | null
  error: unknown
  onStop: () => void
  onRetranslate: () => void
  onWrite: (exclude: ContextPart[]) => void
  onExpand: () => void
  onSaveText: () => void
  onAccepted: (detail: ChapterDetail) => void
  /** M28: check findings and whole-book findings are drawn in the text */
  check: ReturnType<typeof useChapterCheck>
  onFixIssue: (issue: LogicIssue) => void
  onDismissIssue: (issue: LogicIssue) => void
}

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

/** The chapter text card: live draft, editor with selection, draft/save buttons and passage rewrite. */
export default function ChapterEditor({
  slug,
  number,
  chapter,
  editorRef,
  content,
  setContent,
  streamText,
  progress,
  target,
  expandTarget,
  hasDraft,
  locked,
  isTranslation,
  autopilotRunning,
  dirtyContent,
  busy,
  notice,
  error,
  onStop,
  onRetranslate,
  onWrite,
  onExpand,
  onSaveText,
  onAccepted,
  check,
  onFixIssue,
  onDismissIssue,
}: Props) {
  const { t } = useTranslation()
  const [searchParams] = useSearchParams()
  const quote = searchParams.get('q')
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null)
  const [passageActive, setPassageActive] = useState(false)
  // M28: findings drawn in the text; the one at the cursor shows its card
  const [caret, setCaret] = useState<number | null>(null)
  const marks = useMemo(
    () => (hasDraft && streamText === null ? editorMarks(content, check.report, chapter.issues ?? [], number) : []),
    [content, check.report, chapter.issues, number, hasDraft, streamText],
  )
  const found = caret === null ? -1 : marks.findIndex((m) => m.start <= caret && caret <= m.end)
  const active = found >= 0 ? found : null
  // M28: style deviation per paragraph; the one at the cursor is explained below the editor
  const drift = useStyleDrift(slug, content, hasDraft && streamText === null && !isTranslation)
  const [driftAt, setDriftAt] = useState<number | null>(null)
  const driftParagraph = (driftAt === null ? null : drift?.paragraphs.find((p) => p.start <= driftAt && driftAt <= p.end)) ?? null
  const markActions: MarkActions = {
    canReplace: !locked && !check.stale,
    disabled: !!busy || passageActive || autopilotRunning,
    onApply: (issue, r) => check.applyReplacement(issue, r),
    onIgnore: (issue) => void check.ignoreIssue(issue),
    onAddWord: (issue) => void check.addWord(issue),
    onFix: onFixIssue,
    onDismiss: onDismissIssue,
  }
  const [exclude, setExclude] = useState<ContextPart[]>([])
  const confirmBudget = useBudgetConfirm()
  // M25: before the first draft, show what Claude receives
  const canDraft = !locked && !hasDraft && !isTranslation && chapter.status !== 'planned'
  // Kept while the draft streams: its estimate is shown in the live view
  const context = useDraftContext(slug, number, exclude, canDraft)
  function startDraft() {
    if (context && !confirmBudget(context.estimate)) return
    onWrite(exclude)
  }
  // Live counter only; the Expand button uses the saved count the backend checks
  const words = countWords(streamText ?? content)
  // M28: focus mode: the editor alone on the whole screen, the cursor line kept in the middle
  const [focusMode, setFocusMode] = useState(false)
  const canFocus = hasDraft && streamText === null
  const focus = focusMode && canFocus
  useEffect(() => {
    if (!focus) return
    document.body.classList.add('focus-lock')
    editorRef.current?.focus()
    return () => document.body.classList.remove('focus-lock')
  }, [focus, editorRef])

  useEffect(() => {
    if (!chapter || !quote) return
    const el = editorRef.current
    if (!el) return
    const lower = chapter.content.toLowerCase()
    // Search for the quote exactly, otherwise by its first words
    let idx = lower.indexOf(quote.toLowerCase())
    let length = quote.length
    if (idx < 0) {
      const head = quote.split(/\s+/).slice(0, 4).join(' ').toLowerCase()
      idx = lower.indexOf(head)
      length = head.length
    }
    if (idx < 0) return
    selectInEditor(el, idx, length, lower.length)
  }, [chapter, quote, editorRef])

  return (
    <section className={`card stack${focus ? ' focus-mode' : ''}`}>
      {focus ? (
        <FocusBar
          words={words}
          target={target}
          canSave={!locked && !busy && dirtyContent}
          onSave={onSaveText}
          onExit={() => setFocusMode(false)}
        />
      ) : (
        <div className="row spread">
          <h3>{t('chapter.text')}</h3>
          <div className="row">
            <span className="muted">{t('chapter.wordsOfTarget', { n: words, target })}</span>
            {canFocus && (
              <button
                className="small secondary"
                onClick={() => {
                  setFocusMode(true)
                  // Centre the line the cursor is in right away
                  const el = editorRef.current
                  if (el) setCaret(el.selectionStart)
                }}
              >
                <Maximize2 size={14} aria-hidden /> {t('editorInsight.focus.enter')}
              </button>
            )}
          </div>
        </div>
      )}
      {streamText !== null ? (
        <DraftProgress
          progress={progress}
          streamText={streamText}
          beats={chapter.beats}
          estimate={!hasDraft ? context?.estimate.cost_usd : undefined}
        />
      ) : hasDraft ? (
        <div className="editor-wrap">
          <EditorOverlay
            editorRef={editorRef}
            content={content}
            marks={marks}
            active={active}
            card={active !== null && <EditorMarkCard mark={marks[active]} actions={markActions} />}
            onJump={(m) => selectInEditor(editorRef.current, m.start, 0, content.length)}
            drift={drift?.paragraphs}
            typewriter={focus}
            caret={caret}
          />
          <textarea
            ref={editorRef}
            className="editor overlaid"
            aria-label={t('chapter.text')}
            rows={24}
            value={content}
            readOnly={locked || passageActive || autopilotRunning}
            onChange={(e) => setContent(e.target.value)}
            onSelect={(e) => {
              const el = e.currentTarget
              setSelection(el.selectionEnd > el.selectionStart ? { start: el.selectionStart, end: el.selectionEnd } : null)
              setCaret(el.selectionStart === el.selectionEnd ? el.selectionStart : null)
              setDriftAt(el.selectionStart)
            }}
            onKeyDown={(e) => {
              if (e.key !== 'Escape') return
              // Escape closes an open card first, then leaves focus mode
              if (active === null && focus) setFocusMode(false)
              setCaret(null)
            }}
          />
        </div>
      ) : (
        <p className="muted">{t('chapter.noText')}</p>
      )}
      {drift && streamText === null && <StyleDriftPanel paragraph={driftParagraph} />}
      {context && streamText === null && <ContextInspector report={context} exclude={exclude} onExcludeChange={setExclude} />}

      {!locked && (
        <div className="row">
          {busy === 'draft' ? (
            <button className="danger" onClick={onStop}>{t('chapter.stop')}</button>
          ) : !hasDraft && isTranslation ? (
            <button disabled={!!busy} onClick={onRetranslate}>
              {busy === 'retranslate' ? t('common.working') : t('translation.translateNow')}
            </button>
          ) : !hasDraft && chapter.status === 'planned' ? (
            <span className="hint">{t('chapter.planFirst')}</span>
          ) : !hasDraft ? (
            <button disabled={!!busy} onClick={startDraft}>{t('chapter.write')}</button>
          ) : (
            <button className="secondary" disabled={!!busy || !dirtyContent} onClick={onSaveText}>
              {t('chapter.saveText')}
            </button>
          )}
        </div>
      )}
      {hasDraft && !isTranslation && !autopilotRunning && (streamText === null ? chapter.word_count < expandTarget : locked) && (
        <div className="row">
          {busy === 'draft' ? (
            <button className="danger" onClick={onStop}>{t('chapter.stop')}</button>
          ) : (
            <>
              <button className="secondary" disabled={!!busy} onClick={onExpand}>{t('lengthLimits.expand')}</button>
              <span className="hint">{t('lengthLimits.expandHint', { target: expandTarget })}</span>
              <InfoTip text={t('lengthLimits.expandTip')} />
            </>
          )}
        </div>
      )}
      {notice && <p className="hint">{notice}</p>}
      <ErrorMessage error={error} />
      {!locked && hasDraft && !isTranslation && streamText === null && (
        <PassageRewrite
          slug={slug}
          number={number}
          content={content}
          selection={selection}
          disabled={!!busy}
          onActiveChange={setPassageActive}
          onAccepted={(detail) => {
            onAccepted(detail)
            setSelection(null)
          }}
        />
      )}
    </section>
  )
}
