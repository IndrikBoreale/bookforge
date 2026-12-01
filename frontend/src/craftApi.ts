import { request, p, type Model } from './api'

// Editorial craft review (M17).
// Types come from the generated OpenAPI schema (see api.ts).

export type CraftOverview = Model<'CraftOverview'>
export type CraftMetrics = Model<'CraftMetrics'>
export type CraftMarker = Model<'Marker'>
export type CraftMarkerKind = CraftMarker['kind']
export type CraftScene = Model<'SceneMetrics'>
export type Person = CraftMetrics['person']
export type CraftSegment = Model<'Segment'>
export type CraftComparison = Model<'Comparison'>
export type SceneReview = Model<'SceneReview'>
export type CraftFinding = Model<'app__craft__service__Finding'>
export type FindingCategory = CraftFinding['category']
export type CraftReview = Model<'CraftReview'>

export const craftApi = {
  getCraft: (slug: string, n: number) => request<CraftOverview>(`${p(slug)}/chapters/${n}/craft`),
  runCraftReview: (slug: string, n: number) =>
    request<CraftOverview>(`${p(slug)}/chapters/${n}/craft/review`, { method: 'POST' }),
}
