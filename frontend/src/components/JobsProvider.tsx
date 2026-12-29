import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { costsMayHaveChanged, useCostUpdates } from '../costUpdates'
import { jobsApi } from '../jobsApi'
import { useApiData, usePolling } from '../useApi'
import { isRunning, isWaiting, JobsContext } from '../useJobs'

const WATCHED_MS = 2000 // while a page waits for the result
const FAST_MS = 5000 // while something runs
const SLOW_MS = 30000

/** Loads the job list for the sidebar and the pages, and tells the cost display about it. */
export default function JobsProvider({ children }: { children: ReactNode }) {
  const { data, setData, reload } = useApiData(() => jobsApi.list(), [])
  const [watchers, setWatchers] = useState(0)
  const watch = useCallback(() => {
    setWatchers((n) => n + 1)
    return () => setWatchers((n) => n - 1)
  }, [])

  const jobs = useMemo(() => data?.jobs ?? [], [data])
  const active = jobs.some(isRunning) || (jobs.some(isWaiting) && !data?.held)
  // The list is only a hint: a failed poll keeps the last one and tries again later.
  usePolling(true, reload, !active ? SLOW_MS : watchers ? WATCHED_MS : FAST_MS)
  // A request may have started a job: list it at once and follow it at the fast pace
  useCostUpdates(reload)

  const lastCall = data?.last_call
  const ended = jobs.filter((j) => !isRunning(j) && !isWaiting(j)).map((j) => j.id).join()
  // Also for the first list: a call may have been recorded after the costs were loaded, before it.
  // The end of a job counts by itself: it stores its result after its last call, or makes none.
  useEffect(() => {
    if (lastCall !== undefined) costsMayHaveChanged()
  }, [lastCall, ended])

  const state = useMemo(() => ({ list: data, jobs, reload, show: setData, watch }), [data, jobs, reload, setData, watch])
  return <JobsContext value={state}>{children}</JobsContext>
}
