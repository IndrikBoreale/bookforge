import { request, json, p, type Body, type Model } from './api'

// In-story timeline, per-chapter entity state (M12) and the story timeline built from the script.
// Types come from the generated OpenAPI schema (see api.ts).

export type TimelineEntry = Model<'TimelineEntry'>
export type StateStatus = TimelineEntry['status']
export type EntityState = Model<'EntityState'>
export const STATE_FIELDS = [
  'location',
  'condition',
  'knowledge',
  'possessions',
  'relationships',
  'special',
] as const satisfies readonly (keyof EntityState)[]
export type StateField = (typeof STATE_FIELDS)[number]
export type StateFields = Pick<EntityState, StateField>
export type ChapterTimeline = Model<'ChapterTimeline'>
export type TimelineOverview = Model<'TimelineOverview'>
export type MergedState = Model<'MergedState'>
export type StateAsOf = Model<'StateAsOf'>
export type StateConflict = Model<'StateConflict'>
export type StateCheckReport = Model<'StateCheckReport'>
export type ScriptEvent = Model<'ScriptEvent'>
export type ScriptEventInput = Body<'ScriptEventInput'>
export type ScriptTimeline = Model<'ScriptTimeline'>
export type AdoptResult = Model<'AdoptResult'>

export const timelineApi = {
  getScriptTimeline: (slug: string) => request<ScriptTimeline>(`${p(slug)}/script-timeline`),
  saveScriptTimeline: (slug: string, events: ScriptEventInput[]) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline`, json('PUT', { events })),
  generateScriptTimeline: (slug: string) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline/generate`, { method: 'POST' }),
  confirmScriptTimeline: (slug: string) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline/confirm`, { method: 'POST' }),
  getTimeline: (slug: string) => request<TimelineOverview>(`${p(slug)}/timeline`),
  stateAsOf: (slug: string, chapter: number) =>
    request<StateAsOf>(`${p(slug)}/timeline/state?chapter=${chapter}`),
  setTimelineEntry: (
    slug: string,
    n: number,
    data: { time_anchor?: string; duration?: string; events?: string[]; status?: StateStatus },
  ) => request<TimelineEntry>(`${p(slug)}/timeline/${n}`, json('PUT', data)),
  proposeTimeline: (slug: string, n: number) =>
    request<ChapterTimeline>(`${p(slug)}/timeline/${n}/propose`, { method: 'POST' }),
  confirmTimeline: (slug: string, n: number) =>
    request<ChapterTimeline>(`${p(slug)}/timeline/${n}/confirm`, { method: 'POST' }),
  checkState: (slug: string, n: number) =>
    request<StateCheckReport>(`${p(slug)}/timeline/${n}/check`, { method: 'POST' }),
  createState: (slug: string, n: number, data: Partial<StateFields> & { entity_id: number }) =>
    request<EntityState>(`${p(slug)}/timeline/${n}/states`, json('POST', data)),
  updateState: (slug: string, id: number, data: Partial<StateFields> & { status?: StateStatus }) =>
    request<EntityState>(`${p(slug)}/timeline/states/${id}`, json('PATCH', data)),
  deleteState: (slug: string, id: number) =>
    request<void>(`${p(slug)}/timeline/states/${id}`, { method: 'DELETE' }),
}
