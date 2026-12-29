import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail, type DraftEvent } from '../chaptersApi'
import { useFormat } from '../useFormat'
import { beginLockingRequest } from './lockingRequests'
import { useDraftProgress } from './useDraftProgress'
import { useErrorText } from './useErrorText'

type Options = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  /** Shows a chapter and keeps unsaved input; `replaceText` always shows its text. */
  apply: (detail: ChapterDetail, replaceText?: boolean) => void
  /** Shows a chapter without touching the fields. */
  showChapter: (detail: ChapterDetail) => void
  /** Shows an error of an action and loads the chapter again if this page is out of date. */
  fail: (error: unknown) => void
  /** Loads the chapter again and keeps unsaved input (`useChapterLock`). */
  refresh: (after: 'written' | 'failed') => void
  /** This page starts the writing, and the author has agreed to what it replaces; false: it is over. */
  writes: (own: boolean) => void
  /** A new text is there. */
  onText: () => void
  setFeedback: Dispatch<SetStateAction<string>>
  setBusy: Dispatch<SetStateAction<string | null>>
  setNotice: Dispatch<SetStateAction<string | null>>
  setError: Dispatch<SetStateAction<unknown>>
}

type Follow = (onEvent: (event: DraftEvent) => void, signal: AbortSignal) => Promise<void>
/** What only the page that starts the writing does: before it, and once the text is stored. */
type Own = { save: () => Promise<unknown>; onStored?: () => void }

/**
 * Claude writes the chapter in a background job of the backend (draft, rewrite, fix, expansion);
 * this page follows it live. It joins a job that runs already (`chapter.running`: started before a
 * reload, by an earlier view or in another tab). Leaving only stops following, `stop` ends the job.
 */
export function useChapterWriting({ slug, number, chapter, apply, showChapter, fail, refresh, writes, onText, setFeedback, setBusy, setNotice, setError }: Options) {
  const { t } = useTranslation()
  const errorText = useErrorText()
  const fmt = useFormat()
  const progress = useDraftProgress()
  const [streamText, setStreamText] = useState<string | null>(null)
  // Claude writes for sure: until then a refused start still leaves everything as it was
  const [started, setStarted] = useState(false)
  // `begun`: the job runs for sure, so this page may go away; `stopped`: cancelled before that
  const active = useRef<{ controller: AbortController; begun: boolean; stopped: boolean } | null>(null)
  const left = useRef(false)
  const latest = useRef(chapter)
  useEffect(() => {
    latest.current = chapter
  })

  const cancel = () => chaptersApi.cancelWriting(slug, number).catch((err: unknown) => setNotice(errorText(err)))

  async function follow(send: Follow, own?: Own) {
    if (active.current) return
    const run = { controller: new AbortController(), begun: !own, stopped: false }
    active.current = run
    setError(null)
    setNotice(null)
    setBusy('draft')
    setStreamText('')
    setStarted(!own)
    progress.start()
    // Until the backend reports the job, a view opened meanwhile learns of it from here
    const reported = own ? beginLockingRequest(slug, number, 'draft') : null
    let sent = !own
    let begun = false
    let ended = false
    let failure: unknown = null
    let usage: Extract<DraftEvent, { type: 'usage' }> | null = null

    const onEvent = (event: DraftEvent) => {
      const error = event.type === 'error' ? new ApiError(event.code, event.params) : null
      if (!run.begun) {
        run.begun = true
        reported?.(null, error)
        // A refused start is no job of this page: a cancel would end the one of another tab
        if (run.stopped && !error) void cancel()
        if (left.current) return run.controller.abort()
      }
      progress.handle(event)
      if (event.type === 'started') {
        begun = true
        setStarted(true)
      }
      ended ||= event.type === 'done' || event.type === 'cancelled' || error !== null
      if (event.type === 'usage') usage = event
      else if (event.type === 'text') setStreamText((s) => (s ?? '') + event.text)
      else if (event.type === 'status') setNotice(t(`progress.${event.code}`))
      else if (event.type === 'cancelled') {
        setNotice(t('chapter.notCompleted.draft'))
        refresh('failed')
      } else if (event.type === 'done') {
        if (own) {
          writes(false)
          apply(event.chapter, true)
          own.onStored?.()
        } else {
          // May be long ago, e.g. before the computer slept: only the chapter knows what is there now.
          // Input typed here before the page knew of the job stays.
          refresh('written')
          setFeedback((typed) => (typed.trim() === event.chapter.versions[0]?.feedback ? '' : typed))
        }
        onText()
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
      } else if (error) {
        if (!begun) {
          if (own) writes(false)
          return fail(error)
        }
        // The job failed, maybe after the text was stored: the chapter says so (`unfinished`)
        if (own) setError(error)
        refresh('failed')
      }
    }

    try {
      await own?.save()
      if (run.stopped) return setNotice(t('chapter.notCompleted.draft'))
      sent = true
      if (own) writes(true)
      await send(onEvent, run.controller.signal)
      if (!ended) throw new ApiError('network')
    } catch (err) {
      failure = err
      const refused = err instanceof ApiError && err.code !== 'network'
      if (run.controller.signal.aborted) return
      if (own && (!sent || refused)) {
        writes(false)
        fail(err)
      }
      else if (own && latest.current) {
        // The connection broke, the job may go on: locked until `useChapterLock` knows
        setError(new ApiError('network'))
        showChapter({ ...latest.current, running: 'draft' })
      }
    } finally {
      if (!run.begun) reported?.(null, failure)
      active.current = null
      setStreamText(null)
      setStarted(false)
      setBusy(null)
    }
  }

  useEffect(() => {
    left.current = false
    return () => {
      left.current = true
      // A start still under way goes through first (`onEvent`)
      if (active.current?.begun) active.current.controller.abort()
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- joins a job outside of React
    if (chapter?.running === 'draft') void follow((onEvent, signal) => chaptersApi.joinWriting(slug, number, onEvent, signal))
    // Once per loaded chapter: if the connection breaks, `useChapterLock` loads it again
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter])

  function stop() {
    if (active.current && !active.current.begun) active.current.stopped = true
    else void cancel()
  }

  // Not before the job of an earlier view is there, nor once the text is stored
  const canStop =
    (streamText !== null || chapter?.running === 'draft') && progress.state.phase !== 'saving' && progress.state.phase !== 'extracting'
  return { streamText, started, progress: progress.state, write: follow, stop: canStop ? stop : null }
}
