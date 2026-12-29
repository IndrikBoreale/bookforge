import { request, json, p, type Model, post } from './api'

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
export type OverallInsight = Model<'OverallInsight'>
export type ProjectInsight = Model<'ProjectInsight'>
export type Projection = Model<'Projection'>
export type AiSettings = Model<'AiSettings'>
export type ProfileSetting = Model<'ProfileSetting'>
export type ProfileOverride = Model<'ProfileOverride'>
/** The changed fields of one function; null clears a field, a missing one stays as it is. */
export type ProfileChange = Partial<ProfileOverride>
export type Effort = ProfileSetting['effort']
export const EFFORTS: Effort[] = ['low', 'medium', 'high', 'xhigh', 'max']
export type Preset = NonNullable<AiSettings['preset']>
export const PRESETS: Preset[] = ['balanced', 'best', 'economical']

export const costsApi = {
  overallCosts: (since?: Date) =>
    request<OverallUsage>(since ? `/api/costs?since=${encodeURIComponent(since.toISOString())}` : '/api/costs'),
  getPricing: () => request<Pricing>('/api/costs/pricing'),
  savePricing: (data: Pricing) => request<Pricing>('/api/costs/pricing', json('PUT', data)),
  resetPricing: () => request<Pricing>('/api/costs/pricing', { method: 'DELETE' }),
  refreshPricing: () => post<PriceUpdate>('/api/costs/pricing/refresh'),
  projectCosts: (slug: string) => request<ProjectUsage>(`${p(slug)}/costs`),
  setBudget: (slug: string, limit_usd: number | null) =>
    request<Budget>(`${p(slug)}/costs/budget`, json('PUT', { limit_usd })),
  estimateCost: (slug: string, action: CostAction, chapter?: number) =>
    request<CostEstimate>(
      `${p(slug)}/costs/estimate?action=${action}${chapter ? `&chapter=${chapter}` : ''}`,
    ),
  overallInsight: () => request<OverallInsight>('/api/costs/insight'),
  projectInsight: (slug: string) => request<ProjectInsight>(`${p(slug)}/costs/insight`),
  aiProfiles: () => request<AiSettings>('/api/costs/ai-profiles'),
  /** replace_own: the author agreed to lose their own settings; without it those stay (409). */
  chooseAiPreset: (preset: Preset, replace_own: boolean) =>
    request<AiSettings>('/api/costs/ai-preset', json('PUT', { preset, replace_own })),
  /** Here replace_own is about what is ignored in the file: a change would drop it. */
  saveAiProfiles: (profiles: Record<string, ProfileChange>, replace_own: boolean) =>
    request<AiSettings>('/api/costs/ai-profiles', json('PATCH', { profiles, replace_own })),
  resetAiProfiles: (replace_own: boolean) =>
    request<AiSettings>(`/api/costs/ai-profiles?replace_own=${replace_own}`, { method: 'DELETE' }),
  resetAiProfile: (profile: string, replace_own: boolean) =>
    request<AiSettings>(`/api/costs/ai-profiles/${encodeURIComponent(profile)}?replace_own=${replace_own}`, {
      method: 'DELETE',
    }),
}
