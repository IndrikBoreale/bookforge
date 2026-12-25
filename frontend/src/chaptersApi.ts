import { fetchOrThrow, readSse, request, json, p, BUDGET_EXCEEDED, confirmBudget, withBudgetHeader, type Body, type Model, post, del } from './api'
import type { ServerJob } from './jobsApi'

// Chapters, planning workflow, logic fixes, diff, passage rewrite (M3, M3.1, M16).
// Types come from the generated OpenAPI schema (see api.ts).

export type Chapter = Model<'Chapter'>
/** Workflow order: planned -> plan_approved -> review_pending -> auto_checked -> approved */
export type ChapterStatus = Chapter['status']
/** Statuses without chapter text */
export const PLAN_STATUSES: readonly ChapterStatus[] = ['planned', 'plan_approved']
export type LogicIssue = Model<'LogicIssue'>
export type PlanningStatus = Model<'PlanningStatus'>
export type VersionInfo = Model<'VersionInfo'>
export type ChapterDetail = Model<'ChapterDetail'>
export type DiffSegment = Model<'DiffSegment'>
export type DiffResult = Model<'DiffResult'>
export type DiffRequest = Body<'DiffRequest'>
export type PassageRequest = Body<'PassageRequest'>
export type PassageEvent =
  | { type: 'text'; text: string; variant?: number }
  /** `variants`: all finished variants (M26); `text` is the first */
  | { type: 'done'; text: string; variants?: string[] }
  | { type: 'error'; code: string; params: Record<string, unknown> }
export type ContextReport = Model<'ContextReport'>
export type Briefing = Model<'Briefing'>
export type ContextSection = Model<'ContextSection'>
/** Per-chapter context parts that may be left out of a draft (M25) */
export type ContextPart = NonNullable<Body<'DraftRequest'>['exclude']>[number]
/** Steps of a streamed draft (M25) */
export type DraftPhase = 'context' | 'writing' | 'saving' | 'extracting'
export type DraftUsage = { calls: number; input_tokens: number; output_tokens: number; cost_usd: number }
export type DraftEvent =
  | { type: 'started'; at: string }
  | { type: 'text'; text: string }
  | { type: 'phase'; phase: DraftPhase }
  | { type: 'scene'; index: number }
  | ({ type: 'usage' } & DraftUsage)
  | { type: 'status'; code: string }
  /** The author cancelled it: nothing was stored */
  | { type: 'cancelled' }
  | { type: 'done'; chapter: ChapterDetail; warning: { code: string; params: Record<string, unknown> } | null }
  | { type: 'error'; code: string; params: Record<string, unknown> }

/** While a chapter is written the backend shows a sign of life twice a second. Without one it is gone, even
 * if the connection stays open: the dev server's proxy does not end it. */
const MAX_SILENCE = 10_000

export const chaptersApi = {
  listChapters: (slug: string) => request<Chapter[]>(`${p(slug)}/chapters`),
  createChapter: (slug: string, data: { title: string; brief: string }) =>
    request<Chapter>(`${p(slug)}/chapters`, json('POST', data)),
  getChapter: (slug: string, n: number) => request<ChapterDetail>(`${p(slug)}/chapters/${n}`),
  updateChapter: (slug: string, n: number, data: Partial<Pick<Chapter, 'title' | 'brief' | 'beats'>>) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}`, json('PATCH', data)),
  deleteChapter: (slug: string, n: number) =>
    del(`${p(slug)}/chapters/${n}`),
  generateBeats: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/beats`),
  saveChapterContent: (slug: string, n: number, content: string) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/content`, json('PUT', { content })),
  getVersion: (slug: string, n: number, v: number) =>
    request<VersionInfo & { content: string }>(`${p(slug)}/chapters/${n}/versions/${v}`),
  extractEntities: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/extract-entities`),
  approveChapter: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/approve`),
  reopenChapter: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/reopen`),
  planningStatus: (slug: string) => request<PlanningStatus>(`${p(slug)}/chapters/planning`),
  /** M27: scene plans for every planned chapter without one, as a background job */
  startScenePlans: (slug: string) => post<ServerJob>(`${p(slug)}/chapters/planning/beats`),
  scenePlansJob: (slug: string) => request<ServerJob | null>(`${p(slug)}/chapters/planning/beats`),
  cancelScenePlans: (slug: string) =>
    post<ServerJob>(`${p(slug)}/chapters/planning/beats/cancel`),
  planChapters: (slug: string) => post<Chapter[]>(`${p(slug)}/chapters/planning`),
  /** M29: what to know before writing the chapter (no Claude call) */
  briefing: (slug: string, n: number) => request<Briefing>(`${p(slug)}/chapters/${n}/briefing`),
  approvePlan: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/plan/approve`),
  reopenPlan: (slug: string, n: number) =>
    post<ChapterDetail>(`${p(slug)}/chapters/${n}/plan/reopen`),
  listIssues: (slug: string, status?: LogicIssue['status']) =>
    request<LogicIssue[]>(`${p(slug)}/chapters/issues${status ? `?status=${status}` : ''}`),
  dismissIssue: (slug: string, id: number) =>
    post<LogicIssue>(`${p(slug)}/chapters/issues/${id}/dismiss`),
  /** What Claude receives for a draft, as named parts with tokens and cost (M25). */
  draftContext: (slug: string, n: number, exclude: ContextPart[] = []) =>
    request<ContextReport>(
      `${p(slug)}/chapters/${n}/context${exclude.length ? '?' + exclude.map((k) => `exclude=${k}`).join('&') : ''}`,
    ),
  /** Claude writes the chapter in a background job; the stream follows it (server-sent events over
   * POST) and may be left at any time. */
  streamDraft(
    slug: string,
    n: number,
    feedback: string,
    onEvent: (event: DraftEvent) => void,
    signal?: AbortSignal,
    exclude: ContextPart[] = [],
  ) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/draft`, { feedback, exclude }, onEvent, signal)
  },
  /** Claude fixes a logic error from the whole-book check (same events as streamDraft). */
  streamFix(
    slug: string,
    n: number,
    issueId: number,
    onEvent: (event: DraftEvent) => void,
    signal?: AbortSignal,
    /** The resolution the author chose on the decision card (M26) */
    choice = '',
  ) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/issues/${issueId}/fix`, { choice }, onEvent, signal)
  },
  /** Claude lengthens a chapter below its word target (same events as streamDraft). */
  streamExpand(slug: string, n: number, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/expand`, {}, onEvent, signal)
  },
  /** Follows the draft, rewrite, fix or expansion that runs: everything so far, then live. */
  async joinWriting(slug: string, n: number, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    await readSse<DraftEvent>(await fetchOrThrow(`${p(slug)}/chapters/${n}/writing`, { signal }), onEvent, MAX_SILENCE)
  },
  /** Ends it; nothing is stored. Refused once the text is stored. */
  cancelWriting: (slug: string, n: number) => post<void>(`${p(slug)}/chapters/${n}/writing/cancel`),
  /** The author has seen how the last one ended (`ChapterDetail.unfinished`). */
  forgetUnfinished: (slug: string, n: number) => del(`${p(slug)}/chapters/${n}/writing`),
  async streamChapter(
    url: string,
    body: unknown,
    onEvent: (event: DraftEvent) => void,
    signal?: AbortSignal,
    budgetConfirmed = false,
  ): Promise<void> {
    // Budget used up: the stream ends with this error before any text; ask and retry.
    let retry = false
    const handle = (event: DraftEvent) => {
      if (!budgetConfirmed && event.type === 'error' && event.code === BUDGET_EXCEEDED && confirmBudget(event.params)) {
        retry = true
        return
      }
      onEvent(event)
    }
    await chaptersApi.streamChapterOnce(url, body, handle, signal, budgetConfirmed)
    if (retry) await chaptersApi.streamChapter(url, body, onEvent, signal, true)
  },
  async streamChapterOnce(
    url: string,
    body: unknown,
    onEvent: (event: DraftEvent) => void,
    signal: AbortSignal | undefined,
    budgetConfirmed: boolean,
  ) {
    const init = { ...json('POST', body), signal }
    const response = await fetchOrThrow(url, budgetConfirmed ? withBudgetHeader(init) : init)
    await readSse<DraftEvent>(response, onEvent, MAX_SILENCE)
  },
  diffChapter: (slug: string, n: number, data: DiffRequest) =>
    request<DiffResult>(`${p(slug)}/chapters/${n}/diff`, json('POST', data)),
  acceptPassage: (slug: string, n: number, data: PassageRequest & { replacement: string }) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/passage/accept`, json('POST', data)),
  /** Rewrite one passage as a stream (server-sent events over POST). Stores nothing. */
  async streamPassage(slug: string, n: number, data: PassageRequest, onEvent: (event: PassageEvent) => void, signal?: AbortSignal) {
    const response = await fetchOrThrow(`${p(slug)}/chapters/${n}/passage`, { ...json('POST', data), signal })
    await readSse<PassageEvent>(response, onEvent)
  },
}
