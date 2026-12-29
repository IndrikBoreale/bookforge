import { useEffect, useRef, useState } from 'react'
import { storedError } from './api'
import { jobsApi, type Job, type QueuedTask } from './jobsApi'
import { useAction } from './useApi'
import { isRunning, isWaiting, useJobs, useWatchedJobs } from './useJobs'

/**
 * One kind of Claude task of a book that runs through the queue (M35). `start(call)` adds it with the
 * feature's own route; from then on `job` comes from the shared job list, so it is still there after
 * a change of page or a reload. `onFinished` runs once when it is done, to load what it changed.
 * `active` (waits or runs): lock what the result replaces. Show the state with <QueueStatus>.
 */
export function useQueuedJob({ slug, kind, onFinished }: { slug: string; kind: Job['kind']; onFinished?: () => unknown }) {
  const { list, jobs, reload, show } = useJobs()
  const action = useAction()
  const job = jobs.find((j) => j.project === slug && j.kind === kind && j.queue_id !== null) ?? null
  const waiting = isWaiting(job)
  const running = isRunning(job)
  const active = waiting || running
  useWatchedJobs(active)

  const finished = useRef(onFinished)
  useEffect(() => {
    finished.current = onFinished
  })
  // The task whose end this page still has to notice. Before the first list any of them: it may have
  // ended after the page loaded its data.
  const awaited = useRef<number | 'any' | null>(list ? null : 'any')
  // What the page shows is out of date until `onFinished` has loaded the result
  const [loading, setLoading] = useState(false)
  const id = job?.queue_id ?? null
  const done = job?.status === 'done'
  useEffect(() => {
    if (active) awaited.current = id
    else if (list && id !== null && (awaited.current === id || awaited.current === 'any')) {
      awaited.current = null
      if (!done) return
      setLoading(true)
      void Promise.resolve(finished.current?.()).finally(() => setLoading(false))
    } else if (list && awaited.current === 'any') awaited.current = null
  }, [list, id, active, done])

  function start(call: () => Promise<QueuedTask>) {
    return action.run(async () => {
      const item = await call()
      awaited.current = item.id
      await reload()
      return item
    })
  }

  /** Takes it out of the queue, or how it ended off the list. */
  function remove() {
    if (id !== null) void action.run(async () => show(await jobsApi.remove(id)))
  }

  return {
    job,
    waiting,
    running,
    active,
    /** Being added, waiting, running, or its result is being loaded */
    busy: action.busy || active || loading,
    start,
    remove,
    error: [action.error, job?.error ? storedError(job.error) : null],
  }
}

export type QueuedJob = ReturnType<typeof useQueuedJob>
