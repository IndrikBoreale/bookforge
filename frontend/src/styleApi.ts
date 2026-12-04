import { request, json, p, type Model } from './api'

// Style profile (M2).
// Types come from the generated OpenAPI schema (see api.ts).

export type StyleTargets = Model<'StyleTargets'>
export type StyleSource = Model<'StyleSource'>
export type StyleProfile = Model<'StyleProfile'>
export type StyleOverview = Model<'StyleOverview'>
export type DriftReport = Model<'DriftReport'>
export type ParagraphScore = Model<'ParagraphScore'>
export type DriftAxis = Model<'Reason'>['axis']

export const styleApi = {
  getStyle: (slug: string) => request<StyleOverview>(`${p(slug)}/style`),
  saveStyle: (slug: string, profile: StyleProfile) =>
    request<StyleOverview>(`${p(slug)}/style`, json('PUT', profile)),
  applyStyleSuggestion: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/apply-suggestion`, { method: 'POST' }),
  generateGuideline: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/guideline`, { method: 'POST' }),
  /** M28: local style deviation per paragraph of the (unsaved) editor text */
  paragraphScores: (slug: string, text: string, signal?: AbortSignal) =>
    request<DriftReport>(`${p(slug)}/style/paragraph-scores`, { ...json('POST', { text }), signal }),
}
