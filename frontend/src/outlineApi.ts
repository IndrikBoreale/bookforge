import { request, json, p, type Model } from './api'

// Book outline, plot threads, setups (M11).
// Types come from the generated OpenAPI schema (see api.ts).

export type OutlineEntryInput = Model<'OutlineEntryInput'>
export type OutlineEntry = Model<'OutlineEntry'>
export type Outline = Model<'Outline'>
export type PlotThread = Model<'PlotThread'>
export type ThreadStatus = PlotThread['status']
export const THREAD_STATUSES: ThreadStatus[] = ['opened', 'developed', 'resolved']
export type ThreadEvent = Model<'ThreadEvent'>
export type Setup = Model<'Setup'>
export type SetupStatus = Setup['status']
export const SETUP_STATUSES: SetupStatus[] = ['planted', 'paid_off', 'dropped']
export type SetupInput = Model<'SetupInput'>
export type DeriveResult = Model<'DeriveResult'>
export type PlanStatus = Model<'PlanStatus'>
export type StoryMatrix = Model<'StoryMatrix'>
export type ThreadLane = Model<'ThreadLane'>
export type SetupMark = Model<'SetupMark'>

export const outlineApi = {
  getOutline: (slug: string) => request<Outline>(`${p(slug)}/outline`),
  chapterTarget: (slug: string, number: number) =>
    request<Model<'ChapterTarget'>>(`${p(slug)}/outline/target/${number}`),
  saveOutline: (slug: string, entries: OutlineEntryInput[], target_chapters: number | null) =>
    request<Outline>(`${p(slug)}/outline`, json('PUT', { entries, target_chapters })),
  generateOutline: (slug: string, target_chapters: number | null, instructions: string) =>
    request<Outline>(`${p(slug)}/outline/generate`, json('POST', { target_chapters, instructions })),
  derivePlan: (slug: string, instructions: string) =>
    request<DeriveResult>(`${p(slug)}/outline/derive`, json('POST', { instructions })),
  getPlanStatus: (slug: string) => request<PlanStatus>(`${p(slug)}/outline/status`),
  trackChapter: (slug: string, n: number) =>
    request<unknown>(`${p(slug)}/outline/track/${n}`, { method: 'POST' }),
  listThreads: (slug: string) => request<PlotThread[]>(`${p(slug)}/threads`),
  createThread: (slug: string, data: Partial<PlotThread>) =>
    request<PlotThread>(`${p(slug)}/threads`, json('POST', data)),
  updateThread: (slug: string, id: number, data: Partial<PlotThread>) =>
    request<PlotThread>(`${p(slug)}/threads/${id}`, json('PATCH', data)),
  deleteThread: (slug: string, id: number) =>
    request<void>(`${p(slug)}/threads/${id}`, { method: 'DELETE' }),
  listSetups: (slug: string) => request<Setup[]>(`${p(slug)}/setups`),
  /** M29: chapters against characters, threads and setups (no Claude call) */
  storyMatrix: (slug: string) => request<StoryMatrix>(`${p(slug)}/story-matrix`),
  createSetup: (slug: string, data: Partial<SetupInput>) =>
    request<Setup>(`${p(slug)}/setups`, json('POST', data)),
  updateSetup: (slug: string, id: number, data: Partial<SetupInput>) =>
    request<Setup>(`${p(slug)}/setups/${id}`, json('PATCH', data)),
  deleteSetup: (slug: string, id: number) =>
    request<void>(`${p(slug)}/setups/${id}`, { method: 'DELETE' }),
}
