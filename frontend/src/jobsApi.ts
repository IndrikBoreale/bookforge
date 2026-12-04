import { post, request, type Model } from './api'

// Every running background job across projects (M27).
// Types come from the generated OpenAPI schema (see api.ts).

export type Job = Model<'Job'>
export type JobList = Model<'JobList'>

export const jobsApi = {
  list: () => request<JobList>('/api/jobs'),
  /** Stop a job through its feature's own cancel route (`job.cancel_path`). */
  cancel: (job: Job) => post<unknown>(job.cancel_path!),
}
