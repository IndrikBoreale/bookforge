import { request, json, p, type Model } from './api'

// Style profile (M2).
// Types come from the generated OpenAPI schema (see api.ts).

export type StyleTargets = Model<'StyleTargets'>
export type StyleSource = Model<'StyleSource'>
export type StyleProfile = Model<'StyleProfile'>
export type StyleOverview = Model<'StyleOverview'>

export const styleApi = {
  getStyle: (slug: string) => request<StyleOverview>(`${p(slug)}/style`),
  saveStyle: (slug: string, profile: StyleProfile) =>
    request<StyleOverview>(`${p(slug)}/style`, json('PUT', profile)),
  applyStyleSuggestion: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/apply-suggestion`, { method: 'POST' }),
  generateGuideline: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/guideline`, { method: 'POST' }),
}
