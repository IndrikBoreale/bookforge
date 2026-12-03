import { ApiError, request, json, p, BUDGET_EXCEEDED, confirmBudget, withBudgetHeader, type Body, type Model } from './api'

// Chapters, planning workflow, logic fixes, diff, passage rewrite (M3, M3.1, M16).
// Types come from the generated OpenAPI schema (see api.ts).

export type Chapter = Model<'Chapter'>
/** Workflow order: planned -> plan_approved -> review_pending -> auto_checked -> approved */
export type ChapterStatus = Chapter['status']
export const CHAPTER_WORKFLOW = [
  'planned',
  'plan_approved',
  'review_pending',
  'auto_checked',
  'approved',
] as const satisfies readonly ChapterStatus[]
/** Statuses without chapter text */
export const PLAN_STATUSES: readonly ChapterStatus[] = ['planned', 'plan_approved']
export type LogicIssue = Model<'LogicIssue'>
export type PlanningStatus = Model<'PlanningStatus'>
export type VersionInfo = Model<'VersionInfo'>
export type VersionKind = VersionInfo['kind']
export type ChapterDetail = Model<'ChapterDetail'>
export type DiffSegment = Model<'DiffSegment'>
export type DiffResult = Model<'DiffResult'>
export type DiffRequest = Body<'DiffRequest'>
export type PassageRequest = Body<'PassageRequest'>
export type PassageEvent =
  | { type: 'text'; text: string }
  | { type: 'done'; text: string }
  | { type: 'error'; code: string; params: Record<string, unknown> }
export type DraftEvent =
  | { type: 'text'; text: string }
  | { type: 'status'; code: string }
  | { type: 'done'; chapter: ChapterDetail; warning: { code: string; params: Record<string, unknown> } | null }
  | { type: 'error'; code: string; params: Record<string, unknown> }

export const chaptersApi = {
  listChapters: (slug: string) => request<Chapter[]>(`${p(slug)}/chapters`),
  createChapter: (slug: string, data: { title: string; brief: string }) =>
    request<Chapter>(`${p(slug)}/chapters`, json('POST', data)),
  getChapter: (slug: string, n: number) => request<ChapterDetail>(`${p(slug)}/chapters/${n}`),
  updateChapter: (slug: string, n: number, data: Partial<Pick<Chapter, 'title' | 'brief' | 'beats'>>) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}`, json('PATCH', data)),
  deleteChapter: (slug: string, n: number) =>
    request<void>(`${p(slug)}/chapters/${n}`, { method: 'DELETE' }),
  generateBeats: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/beats`, { method: 'POST' }),
  saveChapterContent: (slug: string, n: number, content: string) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/content`, json('PUT', { content })),
  getVersion: (slug: string, n: number, v: number) =>
    request<VersionInfo & { content: string }>(`${p(slug)}/chapters/${n}/versions/${v}`),
  extractEntities: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/extract-entities`, { method: 'POST' }),
  approveChapter: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/approve`, { method: 'POST' }),
  reopenChapter: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/reopen`, { method: 'POST' }),
  planningStatus: (slug: string) => request<PlanningStatus>(`${p(slug)}/chapters/planning`),
  planChapters: (slug: string) => request<Chapter[]>(`${p(slug)}/chapters/planning`, { method: 'POST' }),
  approvePlan: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/plan/approve`, { method: 'POST' }),
  reopenPlan: (slug: string, n: number) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/plan/reopen`, { method: 'POST' }),
  listIssues: (slug: string, status?: LogicIssue['status']) =>
    request<LogicIssue[]>(`${p(slug)}/chapters/issues${status ? `?status=${status}` : ''}`),
  dismissIssue: (slug: string, id: number) =>
    request<LogicIssue>(`${p(slug)}/chapters/issues/${id}/dismiss`, { method: 'POST' }),
  /** Generate chapter text as a stream (server-sent events over POST). */
  streamDraft(slug: string, n: number, feedback: string, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/draft`, { feedback }, onEvent, signal)
  },
  /** Claude fixes a logic error from the whole-book check (same events as streamDraft). */
  streamFix(slug: string, n: number, issueId: number, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/issues/${issueId}/fix`, {}, onEvent, signal)
  },
  /** Claude lengthens a chapter below its word target (same events as streamDraft). */
  streamExpand(slug: string, n: number, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    return chaptersApi.streamChapter(`${p(slug)}/chapters/${n}/expand`, {}, onEvent, signal)
  },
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
    let response: Response
    try {
      const init = { ...json('POST', body), signal }
      response = await fetch(url, budgetConfirmed ? withBudgetHeader(init) : init)
    } catch {
      throw new ApiError('network')
    }
    if (!response.ok || !response.body) {
      const body = await response.json().catch(() => null)
      const detail = body?.detail
      throw detail?.code ? new ApiError(detail.code, detail.params ?? {}) : new ApiError('unknown')
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 2)
        if (block.startsWith('data: ')) onEvent(JSON.parse(block.slice(6)) as DraftEvent)
      }
    }
  },
  diffChapter: (slug: string, n: number, data: DiffRequest) =>
    request<DiffResult>(`${p(slug)}/chapters/${n}/diff`, json('POST', data)),
  acceptPassage: (slug: string, n: number, data: PassageRequest & { replacement: string }) =>
    request<ChapterDetail>(`${p(slug)}/chapters/${n}/passage/accept`, json('POST', data)),
  /** Rewrite one passage as a stream (server-sent events over POST). Stores nothing. */
  async streamPassage(slug: string, n: number, data: PassageRequest, onEvent: (event: PassageEvent) => void, signal?: AbortSignal) {
    let response: Response
    try {
      response = await fetch(`${p(slug)}/chapters/${n}/passage`, { ...json('POST', data), signal })
    } catch {
      throw new ApiError('network')
    }
    if (!response.ok || !response.body) {
      const body = await response.json().catch(() => null)
      const detail = body?.detail
      throw detail?.code ? new ApiError(detail.code, detail.params ?? {}) : new ApiError('unknown')
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 2)
        if (block.startsWith('data: ')) onEvent(JSON.parse(block.slice(6)) as PassageEvent)
      }
    }
  },
}
