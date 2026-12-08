import { request, p, type Model, post } from './api'
import type { ServerJob } from './jobsApi'

// Editorial craft review (M17).
// Types come from the generated OpenAPI schema (see api.ts).

export type CraftOverview = Model<'CraftOverview'>
export type CraftMetrics = Model<'CraftMetrics'>
export type CraftMarker = Model<'Marker'>
export type CraftMarkerKind = CraftMarker['kind']
export type SceneReview = Model<'SceneReview'>
export type CraftFinding = Model<'app__craft__service__Finding'>
export type CraftReview = Model<'CraftReview'>

export const craftApi = {
  getCraft: (slug: string, n: number) => request<CraftOverview>(`${p(slug)}/chapters/${n}/craft`),
  runCraftReview: (slug: string, n: number) =>
    post<CraftOverview>(`${p(slug)}/chapters/${n}/craft/review`),
  /** Craft reviews of all chapters with a missing or stale review, over the Batch API */
  startBatchJob: (slug: string) => post<ServerJob>(`${p(slug)}/craft/job`),
  batchJob: (slug: string) => request<ServerJob | null>(`${p(slug)}/craft/job`),
  cancelBatchJob: (slug: string) => post<ServerJob>(`${p(slug)}/craft/job/cancel`),
}
