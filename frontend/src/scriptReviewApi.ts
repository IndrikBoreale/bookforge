import { request, json, p, type Model, post } from './api'
import type { QueuedTask } from './jobsApi'

// Script review.
// Types come from the generated OpenAPI schema (see api.ts).

export type ScriptReview = Model<'ScriptReview'>
export type ScriptReviewStatus = ScriptReview['status']
export type Contradiction = Model<'Contradiction'>
export type ScriptExtraction = Model<'ScriptExtraction'>

export const scriptReviewApi = {
  getScriptReview: (slug: string) => request<ScriptReview>(`${p(slug)}/script-review`),
  analyzeScript: (slug: string) =>
    post<QueuedTask>(`${p(slug)}/script-review/analyze`),
  resolveContradiction: (slug: string, id: string, resolution: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/resolve`,
      json('POST', { resolution }),
    ),
  dismissContradiction: (slug: string, id: string) =>
    post<ScriptReview>(`${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/dismiss`),
  reopenContradiction: (slug: string, id: string) =>
    post<ScriptReview>(`${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/reopen`),
  deleteScriptDecision: (slug: string, id: string) =>
    request<ScriptReview>(`${p(slug)}/script-review/decisions/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  adoptScriptEntities: (slug: string, names: string[]) =>
    request<{ created: string[]; skipped: string[] }>(
      `${p(slug)}/script-review/entities`,
      json('POST', { names }),
    ),
}
