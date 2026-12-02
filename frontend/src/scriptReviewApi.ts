import { request, json, p, type Model } from './api'

// Script review.
// Types come from the generated OpenAPI schema (see api.ts).

export type ScriptReview = Model<'ScriptReview'>
export type ScriptReviewStatus = ScriptReview['status']
export type Contradiction = Model<'Contradiction'>
export type ContradictionStatus = Contradiction['status']
export type ScriptExtraction = Model<'ScriptExtraction'>
export type ScriptDecision = Model<'Decision'>

export const scriptReviewApi = {
  getScriptReview: (slug: string) => request<ScriptReview>(`${p(slug)}/script-review`),
  analyzeScript: (slug: string) =>
    request<ScriptReview>(`${p(slug)}/script-review/analyze`, { method: 'POST' }),
  resolveContradiction: (slug: string, id: string, resolution: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/resolve`,
      json('POST', { resolution }),
    ),
  dismissContradiction: (slug: string, id: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/dismiss`,
      { method: 'POST' },
    ),
  reopenContradiction: (slug: string, id: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/reopen`,
      { method: 'POST' },
    ),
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
