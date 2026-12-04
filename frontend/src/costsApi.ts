import { request, json, p, type Model } from './api'

// Costs and budget (M13).
// Types come from the generated OpenAPI schema (see api.ts).

export type UsageTotals = Model<'UsageTotals'>
export type UsageRow = Model<'UsageRow'>
export type Budget = Model<'Budget'>
export type ProjectUsage = Model<'ProjectUsage'>
export type OverallUsage = Model<'OverallUsage'>
export type ModelPrice = Model<'ModelPrice'>
export type Pricing = Model<'Pricing'>
export type PriceUpdate = Model<'PriceUpdate'>
export type CostEstimate = Model<'Estimate'>
export type CostAction = CostEstimate['action']

export const costsApi = {
  overallCosts: (since?: Date) =>
    request<OverallUsage>(since ? `/api/costs?since=${encodeURIComponent(since.toISOString())}` : '/api/costs'),
  getPricing: () => request<Pricing>('/api/costs/pricing'),
  savePricing: (data: Pricing) => request<Pricing>('/api/costs/pricing', json('PUT', data)),
  resetPricing: () => request<Pricing>('/api/costs/pricing', { method: 'DELETE' }),
  refreshPricing: () => request<PriceUpdate>('/api/costs/pricing/refresh', { method: 'POST' }),
  projectCosts: (slug: string) => request<ProjectUsage>(`${p(slug)}/costs`),
  setBudget: (slug: string, limit_usd: number | null) =>
    request<Budget>(`${p(slug)}/costs/budget`, json('PUT', { limit_usd })),
  estimateCost: (slug: string, action: CostAction, chapter?: number) =>
    request<CostEstimate>(
      `${p(slug)}/costs/estimate?action=${action}${chapter ? `&chapter=${chapter}` : ''}`,
    ),
}
