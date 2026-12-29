import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail } from '../chaptersApi'
import { usePolling } from '../useApi'
import { useComeBack } from '../useComeBack'
import { same } from '../useEdits'

/** Requests whose chapter keeps no input meanwhile: the approval and Claude's writing (text), the scene plan (plan). */
export type LockingRequest = NonNullable<ChapterDetail['running']>

/** How often a page that did not start the request asks whether it still runs. */
const POLL_MS = 2_000

type Ended = { key: string; result: ChapterDetail | null; error: unknown }

// Outside of React: a view opened again while its chapter's request still runs must know of it.
const running = new Map<string, LockingRequest>()
const listeners = new Set<(ended?: Ended) => void>()

const keyOf = (slug: string, number: number) => `${slug}/${number}`
const notify = (ended?: Ended) => [...listeners].forEach((listener) => listener(ended))

function subscribe(listener: (ended?: Ended) => void) {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

/** Requests of `run` in `useChapterActions.ts`; the writing is started and followed by `useChapterWriting.ts`. */
export const isLockingRequest = (label: string): label is LockingRequest => label === 'approve' || label === 'beats'

/** Marks the request as running; the returned function ends it with its result or error. */
export function beginLockingRequest(slug: string, number: number, request: LockingRequest) {
  const key = keyOf(slug, number)
  running.set(key, request)
  notify()
  return (result: ChapterDetail | null, error: unknown) => {
    running.delete(key)
    notify({ key, result, error })
  }
}

/** The locking request this page runs for the chapter, whichever view started it. */
function useOwnRequest(slug: string, number: number) {
  const key = keyOf(slug, number)
  return useSyncExternalStore(
    subscribe,
    useCallback(() => running.get(key) ?? null, [key]),
  )
}

/** `onEnd` gets the outcome of that request. */
function useOwnRequestEnd(slug: string, number: number, onEnd: (result: ChapterDetail | null, error: unknown) => void) {
  const key = keyOf(slug, number)
  const latest = useRef(onEnd)
  useEffect(() => {
    latest.current = onEnd
  })
  useEffect(() => subscribe((ended) => ended?.key === key && latest.current(ended.result, ended.error)), [key])
}

type Options = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  /** The view runs an action itself and applies its outcome. */
  busy: boolean
  /** Any request of this page that stores or replaces what the author typed. */
  working: boolean
  /** Plan fields or editor text are unsaved. */
  dirty: boolean
  /** Shows a chapter and keeps unsaved input the author can still save. */
  apply: (detail: ChapterDetail) => void
  /** Shows a chapter without touching the fields. */
  showChapter: (detail: ChapterDetail) => void
  /** Shows an accepted chapter and keeps all unsaved input, though it cannot be saved now. */
  showAccepted: (detail: ChapterDetail) => void
  /** The chapter shown last. */
  loaded: () => ChapterDetail | null
  /** Showing this chapter would drop unsaved notes or an unsaved scene plan. */
  dropsPlan: (next: ChapterDetail) => boolean
  /** There is input that goes when the chapter moves on, e.g. in a tool. */
  holdsInput: () => boolean
  setError: (error: unknown) => void
  /** A request of another page ended without a result; why is known only there. */
  onNotCompleted: (request: LockingRequest) => void
}

function completed(request: LockingRequest, before: ChapterDetail | null, after: ChapterDetail) {
  if (request === 'approve') return after.status === 'approved'
  // `unfinished` says itself why there is no new text
  if (request === 'draft') return !!after.unfinished || after.version_count > (before?.version_count ?? 0)
  return after.beats !== before?.beats
}

type Keep = {
  /** The input of the tools and questions counts too; not after Claude's writing, which closes them itself. */
  tools?: boolean
  /** What the chapter shown now looks like after the page's own action, if nothing else has changed. */
  expected?: (shown: ChapterDetail) => ChapterDetail
}

export type Reload = {
  /** The author has agreed to lose the plan input that the reopened chapter cannot keep. */
  asked?: boolean
  /** The action changes nothing the tools depend on, so their input stays if something else did. */
  tools?: boolean
}

/** What the tools and questions of the chapter view depend on: they may close or start anew with it. */
function movedOn(before: ChapterDetail, next: ChapterDetail) {
  const state = (c: ChapterDetail) => [c.status, c.version_count, c.content, c.issues.map((i) => i.id)]
  return next.running === 'draft' || !same(state(before), state(next))
}

/**
 * The request that locks the chapter: one of this page, or one the backend reports
 * (`chapter.running`: started before a reload, or in another tab). Nobody tells this page how the
 * latter ends, so it loads the chapter until nothing runs any more. `refresh` loads it once, after
 * an answer which says that this page is out of date, or once Claude's writing has ended; so does coming
 * back to the tab. `reload` and `update` show the chapter after an action of this page that changes
 * something else in it. None of them asked about the input, so they never cost any: if showing the
 * chapter would, the page stays as it is and is `outdated`. Also returns the error of a failed poll.
 */
export function useChapterLock({ slug, number, chapter, busy, working, dirty, apply, showChapter, showAccepted, loaded, dropsPlan, holdsInput, setError, onNotCompleted }: Options) {
  const own = useOwnRequest(slug, number)
  const running = chapter?.running ?? null
  const waiting = running !== null && own === null && !busy
  const idle = own === null && running === null && !working
  const latest = useRef({ waiting, running, chapter, dirty, idle, dropsPlan, holdsInput })
  useEffect(() => {
    latest.current = { waiting, running, chapter, dirty, idle, dropsPlan, holdsInput }
  })
  const loading = useRef(false)
  // Claude's writing started here and may go on after the connection broke: the author has agreed to what it replaces
  const agreed = useRef(false)
  const writes = useCallback((own: boolean) => void (agreed.current = own), [])
  const takeAgreed = () => {
    const was = agreed.current
    agreed.current = false
    return was
  }
  // The chapter this page kept showing; any other one shown since ends it
  const [kept, setKept] = useState<ChapterDetail | null>(null)

  /** Leaves the page as it is, with its input, if `next` would drop some; false: `next` can be shown. */
  const keep = (next: ChapterDetail, { tools = true, expected = (shown) => shown }: Keep = {}) => {
    const shown = loaded()
    if (!shown) return false
    const before = expected(shown)
    const { dropsPlan, holdsInput } = latest.current
    if (!(dropsPlan(next) || (tools && holdsInput() && movedOn(before, next)))) return false
    // What this page waited for is over; if it failed, the author learns why
    const changed = before.running || !same(before.unfinished, next.unfinished)
    const stays = changed ? { ...before, running: null, unfinished: next.unfinished } : before
    if (stays !== shown) showChapter(stays)
    setKept(stays)
    return true
  }

  const show = (detail: ChapterDetail, quiet = false) => {
    if (detail.status === 'approved' && latest.current.dirty) {
      // Accepted without this input: the text (of a translation also the title) can be saved once the
      // chapter is open again; the plan stays fixed, so reopening asks before it drops what was typed there
      const known = loaded()?.status === 'approved'
      showAccepted(detail)
      // After a refused or failed action its own error says more
      if (!quiet && !known) setError(new ApiError('chapter.locked', { number }))
    } else apply(detail)
  }

  const pollError = usePolling(
    waiting,
    async () => {
      // One at a time, and none after the end: an old answer would undo what the author did since
      if (loading.current) return
      loading.current = true
      try {
        const detail = await chaptersApi.getChapter(slug, number)
        const { waiting: stillWaiting, running: request, chapter: before } = latest.current
        if (!stillWaiting || !request) return
        // Nothing to show while it runs: showing the chapter again would move the cursor to a search hit.
        // Only the writing is followed live: the page joins it again (`useChapterWriting.ts`).
        if (detail.running === request) return request === 'draft' ? showChapter(detail) : undefined
        setError(null) // Such as the refusal that told this page of the request
        if (!(request === 'draft' && takeAgreed()) && keep(detail, { tools: request !== 'draft' })) return
        show(detail)
        if (!completed(request, before, detail)) onNotCompleted(request)
      } finally {
        loading.current = false
      }
    },
    POLL_MS,
  )
  useComeBack(async () => {
    const before = loaded()
    if (!before || !latest.current.idle) return
    const detail = await chaptersApi.getChapter(slug, number)
    // Overtaken by a save or another load: this answer may be older and would bring the old text back
    if (loaded() !== before || !latest.current.idle) return
    if (!keep(detail)) show(detail)
  })
  /** `after`: an action was refused, or Claude's writing ended or failed. If this load fails too, the error
   * that led here is still the one to show, unless the chapter tells it itself (`unfinished`). */
  const refresh = (after: 'refused' | 'written' | 'failed') => {
    const asked = after !== 'refused' && takeAgreed()
    void chaptersApi.getChapter(slug, number).then(
      (detail) => {
        const kept = !asked && keep(detail, { tools: after === 'refused' })
        if (kept && after === 'refused') return
        // With the text stored, it does not say why the rest failed
        if (detail.unfinished && !(after === 'failed' && detail.unfinished.stored)) setError(null)
        if (!kept) show(detail, after !== 'written')
      },
      () => undefined,
    )
  }
  const update = (detail: ChapterDetail, options?: Keep) => {
    if (!keep(detail, options)) show(detail)
  }
  const reload = ({ asked = false, tools = false }: Reload = {}) =>
    chaptersApi.getChapter(slug, number).then((detail) => (asked ? apply(detail) : update(detail, { tools })), setError)
  // An earlier view of this chapter started the request; a first load may still be under way
  useOwnRequestEnd(slug, number, (result, failure) => {
    if (busy) return
    if (result) apply(result)
    else setError(failure)
    void reload()
  })
  return { lockingRequest: own ?? running, pollError, refresh, update, reload, writes, outdated: kept !== null && kept === chapter }
}
