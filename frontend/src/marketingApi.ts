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
export type MarketingOverview = Model<'MarketingOverview'>
export type MarketingUpdate = Body<'MarketingUpdate'>
export type CoverBrief = Model<'CoverBrief'>
export type APlusModule = Model<'APlusModule'>
export type CreativePart = 'cover_brief' | 'aplus'

export const marketingApi = {
  getMarketing: (slug: string) => request<MarketingOverview>(`${p(slug)}/marketing`),
  saveMarketing: (slug: string, data: MarketingUpdate) =>
    request<MarketingOverview>(`${p(slug)}/marketing`, json('PUT', data)),
  generateMarketing: (slug: string, fields: MarketingField[], feedback = '') =>
    request<MarketingOverview>(`${p(slug)}/marketing/generate`, json('POST', { fields, feedback })),
  // Cover briefing and A+ content: one Claude call each, only on request
  generateCreative: (slug: string, part: CreativePart, feedback = '') =>
    request<MarketingOverview>(
      `${p(slug)}/marketing/${part === 'cover_brief' ? 'cover-brief' : 'aplus'}`,
      json('POST', { feedback }),
    ),
}
