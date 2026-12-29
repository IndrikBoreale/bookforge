import { useState, type Dispatch, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail, type ContextPart, type LogicIssue } from '../chaptersApi'
import { translationApi } from '../translationApi'
import { ask, useLoss } from '../useLoss'
import { backupStatusChanged } from '../useBackupStatus'
import { useDiscardUnsavedInput, useUnsavedInput } from '../useUnsavedInput'
import { AUTOPILOT } from './AutopilotSettingsForm'
import { decisionScope } from './chapterContext'
import { beginLockingRequest, isLockingRequest, type useChapterLock } from './lockingRequests'
import type { useChapterCheck } from './useChapterCheck'
import { useChapterWriting } from './useChapterWriting'

type Options = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  beats: string
  /** Title, notes and scene plan as far as they were changed. */
  changedPlan: () => Partial<Pick<ChapterDetail, 'title' | 'brief' | 'beats'>>
  feedback: string
  setFeedback: Dispatch<SetStateAction<string>>
  /** Plan fields or editor text are unsaved (approve asks first). */
  dirty: boolean
  /** Question if a rewrite of the accepted chapter drops input that cannot be saved, else ''. */
  acceptedLoss: string
  /** The one "save if dirty" (`useChapterDraft.ts`). */
  ensureSaved: () => Promise<string>
  /** Shows a chapter and keeps unsaved input; `replaceText` always shows its text. */
  apply: (detail: ChapterDetail, replaceText?: boolean) => void
  /** Shows a chapter without touching the fields. */
  showChapter: (detail: ChapterDetail) => void
  check: Pick<ReturnType<typeof useChapterCheck>, 'report' | 'setReport' | 'stale'>
  rewriteCost: { confirmBudget: (loss?: string) => boolean }
  setBusy: Dispatch<SetStateAction<string | null>>
  setNotice: Dispatch<SetStateAction<string | null>>
  setError: Dispatch<SetStateAction<unknown>>
  /** Loads the chapter again, only if that costs no input (`useChapterLock`). */
  refresh: (after: 'refused' | 'written' | 'failed') => void
  /** Shows the chapter after an action that is not about its text, likewise. */
  update: ReturnType<typeof useChapterLock>['update']
  /** See `useChapterWriting`. */
  writes: (own: boolean) => void
}

/** Errors of a page that does not know what happened to the chapter: in another tab, or after the connection broke. */
const OUT_OF_DATE = ['chapter.busy', 'chapter.locked', 'chapter.not_approved', 'network']

/** The chapter view's async actions: draft, logic fixes and expansion (`useChapterWriting.ts`), plan and chapter approval, delete. */
export function useChapterActions({
  slug,
  number,
  chapter,
  beats,
  changedPlan,
  feedback,
  setFeedback,
  dirty,
  acceptedLoss,
  ensureSaved,
  apply,
  showChapter,
  check,
  rewriteCost,
  setBusy,
  setNotice,
  setError,
  refresh,
  update,
  writes,
}: Options) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { report, setReport, stale } = check
  const discardAll = useDiscardUnsavedInput()

  // Nothing stores the feedback but the rewrite that uses it: once sent, it is no longer lost
  const [sent, setSent] = useState('')
  useUnsavedInput({ dirty: !!feedback.trim() && feedback !== sent, onDiscard: () => setFeedback('') })

  // Kept until the fix has worked out: its card goes while Claude writes
  const [decision, setDecision] = useState<{ issue: number; choice: string } | null>(null)

  const loss = useLoss()
  /** Warns of what goes when Claude writes: the input of the tools, before the first draft that of the
   * questions. Not what starts the writing (`used`), and not the autopilot's settings: they stay. */
  const lostByWriting = (used = '') =>
    loss(chapter?.version_count ? 'replacesTool' : 'replacesAnswer', ({ temporary, scope }) => !!temporary && scope !== AUTOPILOT && scope !== used)

  function fail(err: unknown) {
    setError(err)
    if (err instanceof ApiError && OUT_OF_DATE.includes(err.code)) refresh('refused')
  }

  const writing = useChapterWriting({
    slug,
    number,
    chapter,
    apply,
    showChapter,
    fail,
    refresh,
    writes,
    onText: () => setReport(null),
    setFeedback,
    setBusy,
    setNotice,
    setError,
  })

  async function run(label: string, action: () => Promise<ChapterDetail | void>) {
    setError(null)
    setNotice(null)
    setBusy(label)
    const end = isLockingRequest(label) ? beginLockingRequest(slug, number, label) : null
    let result: ChapterDetail | void = undefined
    let failure: unknown = null
    try {
      result = await action()
      if (result) apply(result)
    } catch (err) {
      failure = err
      fail(err)
    } finally {
      // Before `setBusy`: this view knows the outcome already, only another one takes it over
      end?.(result ?? null, failure)
      setBusy(null)
    }
  }

  const saveMeta = () => chaptersApi.updateChapter(slug, number, changedPlan())

  /** `confirmBudget`: asks for the first draft, whose estimate the page knows. */
  async function write(withFeedback: boolean, exclude: ContextPart[] = [], confirmBudget = rewriteCost.confirmBudget) {
    if (!confirmBudget(lostByWriting())) return
    setDecision(null)
    const text = withFeedback ? feedback : ''
    setSent(text)
    await writing.write((onEvent, signal) => chaptersApi.streamDraft(slug, number, text, onEvent, signal, exclude), {
      save: ensureSaved,
      onStored: () => withFeedback && setFeedback(''),
    })
    setSent('') // Still there if the rewrite failed
  }

  async function fixIssue(issue: LogicIssue, choice = '') {
    if (!ask(t('chapter.confirmFix', { number }), acceptedLoss, lostByWriting(choice && decisionScope(issue.id)))) return
    setDecision(choice ? { issue: issue.id, choice } : null)
    // Unsaved edits of an open chapter are kept as their own version first
    await writing.write((onEvent, signal) => chaptersApi.streamFix(slug, number, issue.id, onEvent, signal, choice), {
      save: ensureSaved,
      onStored: () => setDecision(null),
    })
  }

  async function expand() {
    if (!ask(t('lengthLimits.confirmExpand', { number }), acceptedLoss, lostByWriting())) return
    setDecision(null)
    await writing.write((onEvent, signal) => chaptersApi.streamExpand(slug, number, onEvent, signal), { save: ensureSaved })
  }

  async function dismissIssue(issue: LogicIssue) {
    await run('issue', async () => {
      await chaptersApi.dismissIssue(slug, issue.id)
      const detail = await chaptersApi.getChapter(slug, number)
      // The chapter may have been reopened, accepted or rewritten elsewhere meanwhile
      update(detail, { expected: (shown) => ({ ...shown, issues: shown.issues.filter((i) => i.id !== issue.id) }) })
    })
  }

  async function generateBeats() {
    await run('beats', async () => {
      // A scene plan has no versions: the one that is replaced cannot be brought back. It may also be
      // one of another tab that this page does not know yet
      const stored = await chaptersApi.getChapter(slug, number)
      if ((beats.trim() || stored.beats.trim()) && !confirm(t('chapter.confirmRegenerateBeats', { number }))) return
      await ensureSaved()
      return chaptersApi.generateBeats(slug, number)
    })
  }

  async function approvePlan() {
    if (!confirm(t('chapter.confirmApprovePlan', { number }))) return
    await run('plan', async () => {
      await ensureSaved()
      return chaptersApi.approvePlan(slug, number)
    })
  }

  async function reopenPlan() {
    // The autopilot needs an approved plan: its settings go until then
    if (ask(loss('replacesSettings', AUTOPILOT))) await run('plan', () => chaptersApi.reopenPlan(slug, number))
  }

  async function retranslateChapter() {
    if (!rewriteCost.confirmBudget()) return
    setSent(feedback)
    await run('retranslate', async () => {
      await ensureSaved()
      const result = await translationApi.retranslate(slug, number, feedback)
      setFeedback('')
      setReport(null)
      return result
    })
    setSent('')
  }

  async function approve() {
    const question = dirty
      ? t('chapter.saveBeforeApprove')
      : report && report.issues.length > 0 && !stale
        ? t('chapter.confirmApproveWithIssues', { number, n: report.issues.length })
        : t('chapter.confirmApprove', { number })
    if (!ask(question, loss('replacesSettings', AUTOPILOT))) return
    await run('approve', async () => {
      await ensureSaved()
      const approved = await chaptersApi.approveChapter(slug, number)
      backupStatusChanged() // The automatic backup begins now
      return approved
    })
  }

  async function removeChapter() {
    if (!confirm(t('chapter.confirmDelete', { number }))) return
    await run('delete', async () => {
      await chaptersApi.deleteChapter(slug, number)
      discardAll()
      navigate(`/projects/${encodeURIComponent(slug)}/chapters`)
    })
  }

  return { ...writing, decision, run, saveMeta, write, fixIssue, expand, dismissIssue, generateBeats, approvePlan, reopenPlan, retranslateChapter, approve, removeChapter }
}
