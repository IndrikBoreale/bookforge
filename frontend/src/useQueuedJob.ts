import { useCallback, useEffect, useRef, useState } from 'react'
import { storedError } from './api'
import { jobsApi, type Job, type QueuedTask } from './jobsApi'
import { useAction, usePolling } from './useApi'
import { isRunning, isWaiting, useJobs, useWatchedJobs } from './useJobs'

const RETRY_MS = 5000

/**
 * One kind of Claude task of a book that runs through the queue (M35). `start(call)` adds it with the
 * feature's own route; from then on `job` comes from the shared job list, so it is still there after
 * a change of page or a reload. `onFinished` loads what it changed once it is done; false (as from
 * `reload` of `useApiData`) means that this failed and is tried again.
 * `busy`: lock what the result replaces. `unsaved`: whether that holds input the author would lose. Show the state with <QueueStatus>.
 */
export function useQueuedJob({ slug, kind, onFinished, unsaved }: {
  slug: string
  kind: Job['kind']
  onFinished?: () => unknown
  unsaved?: () => boolean
}) {
  const { list, jobs, reload, show } = useJobs()
  const action = useAction()
  const job = jobs.find((j) => j.project === slug && j.kind === kind && j.queue_id !== null) ?? null
  const waiting = isWaiting(job)
  const running = isRunning(job)
  const active = waiting || running
  useWatchedJobs(active)

  const latest = useRef({ onFinished, unsaved })
  useEffect(() => {
    latest.current = { onFinished, unsaved }
  })
  // The task whose end this page still has to notice. Before the first list any of them: it may have
  // ended after the page loaded its data.
  const awaited = useRef<number | 'any' | null>(list ? null : 'any')
  // Started here: the author was asked about unsaved input then
  const own = useRef(false)
  // The page shows what was before the result, and stays locked until the result is loaded
  const [stale, setStale] = useState(false)
  // Another tab started the task: the author decides when the result replaces their input, which can
  // be copied until then
  const [offered, setOffered] = useState(false)
  const load = useCallback(async () => {
    setOffered(false)
    if ((await latest.current.onFinished?.()) !== false) setStale(false)
  }, [])
  usePolling(stale && !offered, load, RETRY_MS)
  const ended = useCallback((asked: boolean) => {
    setStale(true)
    if (!asked && latest.current.unsaved?.()) setOffered(true)
    else void load()
  }, [load])

  const id = job?.queue_id ?? null
  const done = job?.status === 'done'
  useEffect(() => {
    if (active) {
      awaited.current = id
      return
    }
    const wanted = awaited.current
    if (!list || wanted === null) return
    awaited.current = null
    if (wanted === 'any') {
      // Most likely the page has its result already: look again without taking the page away
      if (done) void latest.current.onFinished?.()
      return
    }
    // One that is no longer listed ended while this page could not look, or was taken out
    const loads = wanted === id ? done : true
    const asked = own.current
    own.current = false
    if (loads) ended(asked)
  }, [list, id, active, done, ended])

  function start(call: () => Promise<QueuedTask>) {
    return action.run(async () => {
      const item = await call()
      awaited.current = item.id
      own.current = true
      await reload()
      return item
    })
  }

  /** Takes it out of the queue, or how it ended off the list. */
  function remove() {
    if (id === null) return
    void action.run(async () => {
      const left = await jobsApi.remove(id)
      awaited.current = null
      own.current = false
      show(left)
    })
  }

  return {
    job,
    waiting,
    running,
    active,
    /** Being added, waiting, running, or its result is being loaded */
    busy: action.busy || active || stale,
    /** The result is there, but would replace unsaved input: `load` shows it */
    offered,
    load,
    start,
    remove,
    error: [action.error, job?.error ? storedError(job.error) : null],
  }
}

export type QueuedJob = ReturnType<typeof useQueuedJob>
