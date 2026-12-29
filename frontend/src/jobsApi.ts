import { json, post, request, type Model } from './api'

// Every running background job across projects (M27).
// Types come from the generated OpenAPI schema (see api.ts).

export type Job = Model<'Job'>
export type JobList = Model<'JobList'>
/** A Claude task that was added to the queue (M35) */
export type QueuedTask = Model<'QueuedTask'>
/** Scene plans or the whole-book review running as a background job on the server */
export type ServerJob = Model<'ServerJob'>

export const jobsApi = {
  list: () => request<JobList>('/api/jobs'),
  /** Stop a job through its feature's own cancel route (`job.cancel_path`). */
  cancel: (job: Job) => post<unknown>(job.cancel_path!),
  /** Waiting tasks in the order they should run, by `queue_id`. */
  reorder: (ids: number[]) => request<JobList>('/api/queue/order', json('PUT', { ids })),
  /** Takes a waiting task out of the queue, or an ended one off the list. */
  remove: (id: number) => request<JobList>(`/api/queue/${id}`, { method: 'DELETE' }),
  /** Goes on after a restart or an error that held the queue. */
  resume: () => post<JobList>('/api/queue/resume'),
}

export const isServerJobRunning = (job?: ServerJob | null) => job?.status === 'running'
