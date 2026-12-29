import { createContext, useContext, useEffect } from 'react'
import type { Job, JobList } from './jobsApi'

export type JobsState = {
  /** null until the list has been loaded once; a failed poll keeps the last one */
  list: JobList | null
  jobs: Job[]
  reload: () => Promise<unknown>
  /** Shows a newer list, e.g. the answer to a change. */
  show: (list: JobList) => void
  /** Follows the jobs at the fastest pace until the returned function is called. */
  watch: () => () => void
}

export const JobsContext = createContext<JobsState | null>(null)

/** The background jobs of all books, loaded once for the sidebar and every page (`JobsProvider`). */
export function useJobs(): JobsState {
  const state = useContext(JobsContext)
  if (!state) throw new Error('useJobs needs a JobsProvider')
  return state
}

export const isWaiting = (job?: Job | null) => job?.status === 'waiting'
export const isRunning = (job?: Job | null) => job?.status === 'running'

/** Follows the jobs closely while `active`, for a page that waits for one of them. */
export function useWatchedJobs(active: boolean) {
  const { watch } = useJobs()
  useEffect(() => (active ? watch() : undefined), [active, watch])
}
