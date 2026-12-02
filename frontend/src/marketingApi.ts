import { request, json, p, type Body, type Model } from './api'

// KDP texts (M15).
// Types come from the generated OpenAPI schema (see api.ts).

export type MarketingTexts = Model<'MarketingTexts'>
export const MARKETING_FIELDS = [
  'blurb',
  'tagline',
  'keywords',
  'categories',
  'author_bio',
  'excerpt',
] as const satisfies readonly (keyof MarketingTexts)[]
export type MarketingField = (typeof MARKETING_FIELDS)[number]
export type BlurbPlacement = MarketingTexts['blurb_in_export']
export type CategorySuggestion = Model<'CategorySuggestion'>
export type MarketingIssue = Model<'app__marketing__rules__Issue'>
export type MarketingOverview = Model<'MarketingOverview'>
export type MarketingUpdate = Body<'MarketingUpdate'>

export const marketingApi = {
  getMarketing: (slug: string) => request<MarketingOverview>(`${p(slug)}/marketing`),
  saveMarketing: (slug: string, data: MarketingUpdate) =>
    request<MarketingOverview>(`${p(slug)}/marketing`, json('PUT', data)),
  generateMarketing: (slug: string, fields: MarketingField[], feedback = '') =>
    request<MarketingOverview>(`${p(slug)}/marketing/generate`, json('POST', { fields, feedback })),
}
