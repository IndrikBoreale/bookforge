import type { Dispatch, RefObject, SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail, type ContextPart, type DraftEvent, type LogicIssue } from '../chaptersApi'
import { translationApi } from '../translationApi'
import { beginLockingRequest, isLockingRequest } from './lockingRequests'
import type { useChapterCheck } from './useChapterCheck'
import { useDraftProgress } from './useDraftProgress'
import { useErrorText } from './useErrorText'
import { useFormat } from '../useFormat'

type Options = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  title: string
  brief: string
  beats: string
  feedback: string
  setFeedback: Dispatch<SetStateAction<string>>
  /** Plan fields or editor text are unsaved (approve asks first). */
  dirty: boolean
  /** The one "save if dirty" (`useChapterDraft.ts`). */
  ensureSaved: () => Promise<string>
  /** Shows a chapter and keeps unsaved input; `replaceText` always shows its text. */
  apply: (detail: ChapterDetail, replaceText?: boolean) => void
  check: Pick<ReturnType<typeof useChapterCheck>, 'report' | 'setReport' | 'stale'>
  rewriteCost: { confirmBudget: () => boolean }
  abortRef: RefObject<AbortController | null>
  setStreamText: Dispatch<SetStateAction<string | null>>
  setBusy: Dispatch<SetStateAction<string | null>>
  setNotice: Dispatch<SetStateAction<string | null>>
  setError: Dispatch<SetStateAction<unknown>>
  /** Loads the chapter again (`useChapterLock`). */
  refresh: () => void
}

/** Errors of a page that does not know what happened to the chapter: in another tab, or after the connection broke. */
const OUT_OF_DATE = ['chapter.busy', 'chapter.locked', 'network']

/** The chapter view's async actions: draft stream, logic fixes, expansion, plan and chapter approval, delete. */
export function useChapterActions({
  slug,
  number,
  chapter,
  title,
  brief,
  beats,
  feedback,
  setFeedback,
  dirty,
  ensureSaved,
  apply,
  check,
  rewriteCost,
  abortRef,
  setStreamText,
  setBusy,
  setNotice,
  setError,
  refresh,
}: Options) {
  const { t } = useTranslation()
  const errorText = useErrorText()
  const navigate = useNavigate()
  const { report, setReport, stale } = check
  const progress = useDraftProgress()
  const fmt = useFormat()

  function fail(err: unknown) {
    setError(err)
    if (err instanceof ApiError && OUT_OF_DATE.includes(err.code)) refresh()
  }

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

  const saveMeta = () => chaptersApi.updateChapter(slug, number, { title, brief, beats })

  async function runStream(
    start: (onEvent: (event: DraftEvent) => void, signal: AbortSignal) => Promise<void>,
    onDone?: () => void,
  ) {
    setError(null)
    setNotice(null)
    setBusy('draft')
    setStreamText('')
    progress.start()
    const controller = new AbortController()
    abortRef.current = controller
    let usage: Extract<DraftEvent, { type: 'usage' }> | null = null
    try {
      await start((event) => {
        progress.handle(event)
        if (event.type === 'usage') usage = event
        else if (event.type === 'text') setStreamText((s) => (s ?? '') + event.text)
        else if (event.type === 'status') setNotice(t(`progress.${event.code}`))
        else if (event.type === 'done') {
          apply(event.chapter, true)
          onDone?.()
          setReport(null)
          setNotice(
            event.warning
              ? errorText(new ApiError(event.warning.code, event.warning.params))
              : usage?.calls
                ? t('writingInsight.usageDone', {
                    input: fmt.number(usage.input_tokens),
                    output: fmt.number(usage.output_tokens),
                    cost: fmt.money(usage.cost_usd),
                  })
                : null,
          )
        } else if (event.type === 'error') fail(new ApiError(event.code, event.params))
      }, controller.signal)
    } catch (err) {
      if (!controller.signal.aborted) fail(err)
    } finally {
      setStreamText(null)
      setBusy(null)
      abortRef.current = null
    }
  }

  async function write(withFeedback: boolean, exclude: ContextPart[] = []) {
    if (chapter?.version_count && !rewriteCost.confirmBudget()) return
    await runStream(
      async (onEvent, signal) => {
        await ensureSaved()
        await chaptersApi.streamDraft(slug, number, withFeedback ? feedback : '', onEvent, signal, exclude)
      },
      () => setFeedback(''),
    )
  }

  async function fixIssue(issue: LogicIssue, choice = '') {
    if (!confirm(t('chapter.confirmFix', { number }))) return
    await runStream(async (onEvent, signal) => {
      // Unsaved edits of an open chapter are kept as their own version first
      await ensureSaved()
      await chaptersApi.streamFix(slug, number, issue.id, onEvent, signal, choice)
    })
  }

  async function expand() {
    if (!confirm(t('lengthLimits.confirmExpand', { number }))) return
    await runStream(async (onEvent, signal) => {
      await ensureSaved()
      await chaptersApi.streamExpand(slug, number, onEvent, signal)
    })
  }

  async function dismissIssue(issue: LogicIssue) {
    await run('issue', async () => {
      await chaptersApi.dismissIssue(slug, issue.id)
      return chaptersApi.getChapter(slug, number)
    })
  }

  async function approvePlan() {
    if (!confirm(t('chapter.confirmApprovePlan', { number }))) return
    await run('plan', async () => {
      await ensureSaved()
      return chaptersApi.approvePlan(slug, number)
    })
  }

  async function retranslateChapter() {
    if (!rewriteCost.confirmBudget()) return
    await run('retranslate', async () => {
      await ensureSaved()
      const result = await translationApi.retranslate(slug, number, feedback)
      setFeedback('')
      setReport(null)
      return result
    })
  }

  function stop() {
    abortRef.current?.abort()
  }

  async function approve() {
    if (dirty) {
      if (!confirm(t('chapter.saveBeforeApprove'))) return
    } else if (
      !confirm(
        report && report.issues.length > 0 && !stale
          ? t('chapter.confirmApproveWithIssues', { number, n: report.issues.length })
          : t('chapter.confirmApprove', { number }),
      )
    )
      return
    await run('approve', async () => {
      await ensureSaved()
      return chaptersApi.approveChapter(slug, number)
    })
  }

  async function removeChapter() {
    if (!confirm(t('chapter.confirmDelete', { number }))) return
    await run('delete', async () => {
      await chaptersApi.deleteChapter(slug, number)
      navigate(`/projects/${encodeURIComponent(slug)}/chapters`)
    })
  }

  return { progress: progress.state, run, saveMeta, write, stop, fixIssue, expand, dismissIssue, approvePlan, retranslateChapter, approve, removeChapter }
}
