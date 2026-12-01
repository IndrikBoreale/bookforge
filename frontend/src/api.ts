import type { components } from './api.gen'
import i18n from './i18n'

// Types come from the backend's OpenAPI schema (`npm run gen:api` writes api.gen.ts).
// Only shapes the schema cannot express (untyped dict routes, streamed events) are written by hand.

type Schemas = components['schemas']
/** Pydantic marks fields with defaults as optional, but responses always contain every field. */
type Complete<T> = T extends object ? { [K in keyof T]-?: Complete<T[K]> } : T
/** A response model from the backend, with all fields present. */
export type Model<K extends keyof Schemas> = Complete<Schemas[K]>
/** A request body as the backend accepts it (fields with defaults stay optional). */
export type Body<K extends keyof Schemas> = Schemas[K]

export type Project = Model<'Project'>
export type BookLanguage = Project['language']
export type Genre = NonNullable<Project['genre']>
export const GENRES = ['fantasy', 'scifi'] as const satisfies readonly Genre[]
export type GenreSettings = Model<'GenreSettings'>
export type Anglicisms = GenreSettings['anglicisms']
export type GenreInfo = Model<'GenreInfo'>
export type StyleTargets = Model<'StyleTargets'>
export type StyleSource = Model<'StyleSource'>
export type StyleProfile = Model<'StyleProfile'>
export type BookInfo = Model<'BookInfo'>
export type SharedField = Project['series_overrides'][number]
export const SHARED_FIELDS = [
  'extra_genres',
  'genre_settings',
  'style',
  'style_profile',
  'naming_rules',
] as const satisfies readonly SharedField[]

export type Finding = Model<'app__book__review__Finding'>
/** The backend stores `continuity_error` as a plain dict; it always holds an error `{code, params}`. */
export type BookReport = Omit<Model<'BookReport'>, 'continuity_error'> & {
  continuity_error: { code: string; params?: Record<string, unknown> } | null
}
export type PreflightItem = Model<'PreflightItem'>
export type Preflight = Model<'Preflight'>
export type ExportFormat = 'docx' | 'epub' | 'md'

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

export type GlossaryEntry = Model<'GlossaryEntry'>
export type TranslationJob = Model<'TranslationJob'>
export type TranslationOverview = Model<'TranslationOverview'>

export type ScriptFile = Model<'ScriptFile'>
export type ScriptReview = Model<'ScriptReview'>
export type ScriptReviewStatus = ScriptReview['status']
export type Contradiction = Model<'Contradiction'>
export type ContradictionStatus = Contradiction['status']
export type ScriptExtraction = Model<'ScriptExtraction'>
export type ScriptDecision = Model<'Decision'>

export type Entity = Model<'Entity'>
export type EntityType = Entity['type']
export const ENTITY_TYPES = [
  'character',
  'place',
  'organization',
  'item',
  'term',
] as const satisfies readonly EntityType[]
export type EntityStatus = Entity['status']
export type EntityInput = Omit<Entity, 'id' | 'created_at' | 'updated_at'>

export type LibraryItem = Model<'LibraryItem'>
export type LibraryKind = LibraryItem['kind']
export type IndexStatus = LibraryItem['index_status']
export type TextMetrics = Model<'TextMetrics'>
export type LibraryItemDetail = Model<'LibraryItemDetail'>
export type AggregatedMetrics = Model<'AggregatedMetrics'>
export type StyleOverview = Model<'StyleOverview'>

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

export type Issue = Model<'app__checks__models__Issue'>
export type IssueKind = Issue['kind']
export type CheckReport = Model<'CheckReport'>

export type LearnedRule = Model<'LearnedRule'>
export type RuleStatus = LearnedRule['status']
export type LearningRun = Model<'LearningRun'>

export type SyncStatus = Model<'SyncStatus'>
export type SyncResult = Model<'SyncResult'>
export type StyleTemplate = Model<'StyleTemplate'>

// M13: costs and budget
export type UsageTotals = Model<'UsageTotals'>
export type UsageRow = Model<'UsageRow'>
export type Budget = Model<'Budget'>
export type ProjectUsage = Model<'ProjectUsage'>
export type OverallUsage = Model<'OverallUsage'>
export type ModelPrice = Model<'ModelPrice'>
export type Pricing = Model<'Pricing'>
export type CostEstimate = Model<'Estimate'>
export type CostAction = CostEstimate['action']

/** Header that confirms a Claude call although the project budget is used up (M13). */
const BUDGET_HEADER = 'X-BookForge-Budget-Confirmed'
const BUDGET_EXCEEDED = 'costs.budget_exceeded'

function confirmBudget(params: Record<string, unknown>): boolean {
  return window.confirm(i18n.t('costs.budgetConfirm', params))
}

function withBudgetHeader(init?: RequestInit): RequestInit {
  const headers = new Headers(init?.headers)
  headers.set(BUDGET_HEADER, '1')
  return { ...init, headers }
}

// M14: backup and restore
export type BackupManifest = Model<'Manifest'>
export type BackupReason = BackupManifest['reason']
export type BackupStats = Model<'ManifestStats'>
export type ArchiveInfo = Model<'ArchiveInfo'>
export type Notice = Model<'Notice'>
export type RestoreResult = Model<'RestoreResult'>
export type BackupSettings = Model<'BackupSettingsOut'>
export type BackupInfo = Model<'BackupInfo'>

// M11: book outline, plot threads, setups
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

// M12: in-story timeline and per-chapter entity state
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
// Story timeline built from the script
export type ScriptEvent = Model<'ScriptEvent'>
export type ScriptEventInput = Body<'ScriptEventInput'>
export type ScriptTimeline = Model<'ScriptTimeline'>
export type AdoptResult = Model<'AdoptResult'>

// M17: editorial craft review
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

// M19: autopilot with a quality gate per chapter
export type AutopilotSettings = Model<'AutopilotSettings'>
export type AutopilotRun = Model<'AutopilotRun'>
export type AutopilotState = Model<'AutopilotState'>
export type AutopilotEstimate = Model<'AutopilotEstimate'>
export type AutopilotRound = Model<'Round'>
export type AutopilotGate = Model<'GateResult'>
export type AutopilotFinding = Model<'AutopilotFinding'>
export type AutopilotChange = Model<'PassageChange'>

// --- Hand-written: routes that return plain dicts, and streamed events ---

export type Health = {
  status: string
  version: string
  api_key_configured: boolean
  data_dir: string
  default_book_language: BookLanguage
  languagetool: 'ok' | 'unavailable'
  style_model: 'ok' | 'unavailable'
  style_models: Record<Genre, 'ok' | 'unavailable'>
}

export type StyleModelStatus = {
  language: BookLanguage
  genre: Genre
  server_url: string
  own_words: number
  chapter_words: number
  total_words: number
  readiness: 'too_little' | 'first_try' | 'good'
  sources: { item_id: number; title: string; words: number; from_chapters: boolean }[]
  passages: number
  correction_pairs: number
  neutral_pairs: number
  estimated_cost_usd: number
  job: { status: 'in_progress' | 'ended'; passages: number; done: number; failed: number; created_at: string } | null
  export: { train: number; val: number; created_at: string; folder: string } | null
  model: { status: string; language: string; genre?: string | null; base_model: string; trained_at?: string; train_examples?: number } | null
}

export type ParagraphScore = { index: number; offset: number; length: number; text: string; score: number }

export type PassageEvent =
  | { type: 'text'; text: string }
  | { type: 'done'; text: string }
  | { type: 'error'; code: string; params: Record<string, unknown> }

export type DraftEvent =
  | { type: 'text'; text: string }
  | { type: 'status'; code: string }
  | { type: 'done'; chapter: ChapterDetail; warning: { code: string; params: Record<string, unknown> } | null }
  | { type: 'error'; code: string; params: Record<string, unknown> }

/** Backend error with a message key, translated in the UI. */
export class ApiError extends Error {
  code: string
  params: Record<string, unknown>
  constructor(code: string, params: Record<string, unknown> = {}) {
    super(code)
    this.code = code
    this.params = params
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  try {
    return await send<T>(path, init)
  } catch (err) {
    // Budget used up: ask once, then repeat the request with the confirmation header.
    if (err instanceof ApiError && err.code === BUDGET_EXCEEDED && confirmBudget(err.params)) {
      return send<T>(path, withBudgetHeader(init))
    }
    throw err
  }
}

async function send<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError('network')
  }
  if (response.status === 204) return undefined as T
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    if (detail && typeof detail === 'object' && 'code' in detail) {
      throw new ApiError(detail.code, detail.params ?? {})
    }
    throw new ApiError(response.status === 422 ? 'validation' : 'unknown')
  }
  return body as T
}

/** POST that returns a file; filename from Content-Disposition. */
async function download(path: string, fallback: string): Promise<{ blob: Blob; filename: string }> {
  let response: Response
  try {
    response = await fetch(path, { method: 'POST' })
  } catch {
    throw new ApiError('network')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw detail?.code ? new ApiError(detail.code, detail.params ?? {}) : new ApiError('unknown')
  }
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
  return { blob: await response.blob(), filename: decodeURIComponent(match?.[1] ?? fallback) }
}

/** Offer a blob as a file download in the browser. */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})

const p = (slug: string) => `/api/projects/${encodeURIComponent(slug)}`

export const api = {
  health: () => request<Health>('/api/health'),
  getGenre: (genre: Genre, language: BookLanguage) =>
    request<GenreInfo>(`/api/genres/${genre}?language=${language}`),
  syncStatus: () => request<SyncStatus>('/api/sync'),
  syncPull: () => request<SyncResult>('/api/sync/pull', { method: 'POST' }),
  syncPush: () => request<SyncResult>('/api/sync/push', { method: 'POST' }),
  backupSettings: () => request<BackupSettings>('/api/backup/settings'),
  saveBackupSettings: (data: Omit<BackupSettings, 'resolved_folder'>) =>
    request<BackupSettings>('/api/backup/settings', json('PUT', data)),
  inspectArchive: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ArchiveInfo>('/api/backup/inspect', { method: 'POST', body: form })
  },
  importArchive: (file: File, slug: string, replace: boolean) => {
    const form = new FormData()
    form.append('file', file)
    form.append('slug', slug)
    form.append('replace', String(replace))
    return request<RestoreResult>('/api/backup/import', { method: 'POST', body: form })
  },
  listBackups: (slug: string) => request<BackupInfo[]>(`${p(slug)}/backups`),
  createBackup: (slug: string) => request<BackupInfo>(`${p(slug)}/backups`, { method: 'POST' }),
  restoreBackup: (slug: string, name: string, mode: 'replace' | 'copy') =>
    request<RestoreResult>(`${p(slug)}/backups/${encodeURIComponent(name)}/restore`, json('POST', { mode })),
  exportProject: (slug: string) => download(`${p(slug)}/backup/export`, `${slug}.bookforge.zip`),
  listTemplates: () => request<StyleTemplate[]>('/api/style-templates'),
  deleteTemplate: (id: string) =>
    request<void>(`/api/style-templates/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  saveTemplate: (slug: string, name: string) =>
    request<StyleTemplate>(`${p(slug)}/style-template`, json('POST', { name })),
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (data: {
    title: string
    language: BookLanguage
    genre: Genre
    extra_genres?: Genre[]
    description?: string
    template_id?: string
  }) =>
    request<Project>('/api/projects', json('POST', data)),
  getProject: (slug: string) => request<Project>(p(slug)),
  updateProject: (slug: string, data: Partial<Project>) =>
    request<Project>(p(slug), json('PATCH', data)),

  listScript: (slug: string) => request<ScriptFile[]>(`${p(slug)}/script`),
  uploadScript: (slug: string, files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return request<ScriptFile[]>(`${p(slug)}/script`, { method: 'POST', body: form })
  },
  readScript: (slug: string, name: string) =>
    request<{ name: string; content: string }>(`${p(slug)}/script/${encodeURIComponent(name)}`),
  deleteScript: (slug: string, name: string) =>
    request<void>(`${p(slug)}/script/${encodeURIComponent(name)}`, { method: 'DELETE' }),
  getScriptReview: (slug: string) => request<ScriptReview>(`${p(slug)}/script-review`),
  analyzeScript: (slug: string) =>
    request<ScriptReview>(`${p(slug)}/script-review/analyze`, { method: 'POST' }),
  resolveContradiction: (slug: string, id: string, resolution: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/resolve`,
      json('POST', { resolution }),
    ),
  dismissContradiction: (slug: string, id: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/dismiss`,
      { method: 'POST' },
    ),
  reopenContradiction: (slug: string, id: string) =>
    request<ScriptReview>(
      `${p(slug)}/script-review/contradictions/${encodeURIComponent(id)}/reopen`,
      { method: 'POST' },
    ),
  deleteScriptDecision: (slug: string, id: string) =>
    request<ScriptReview>(`${p(slug)}/script-review/decisions/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  adoptScriptEntities: (slug: string, names: string[]) =>
    request<{ created: string[]; skipped: string[] }>(
      `${p(slug)}/script-review/entities`,
      json('POST', { names }),
    ),

  listLibrary: () => request<LibraryItem[]>('/api/library'),
  uploadLibrary: (files: File[], kind: LibraryKind) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    form.append('kind', kind)
    return request<LibraryItem[]>('/api/library', { method: 'POST', body: form })
  },
  getLibraryItem: (id: number) => request<LibraryItemDetail>(`/api/library/${id}`),
  updateLibraryItem: (id: number, data: Partial<Omit<LibraryItem, 'genre'>> & { genre?: Genre | 'both' }) =>
    request<LibraryItem>(`/api/library/${id}`, json('PATCH', data)),
  reindexLibraryItem: (id: number) =>
    request<LibraryItem>(`/api/library/${id}/reindex`, { method: 'POST' }),
  deleteLibraryItem: (id: number) =>
    request<void>(`/api/library/${id}`, { method: 'DELETE' }),

  getStyle: (slug: string) => request<StyleOverview>(`${p(slug)}/style`),
  saveStyle: (slug: string, profile: StyleProfile) =>
    request<StyleOverview>(`${p(slug)}/style`, json('PUT', profile)),
  applyStyleSuggestion: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/apply-suggestion`, { method: 'POST' }),
  generateGuideline: (slug: string) =>
    request<StyleOverview>(`${p(slug)}/style/guideline`, { method: 'POST' }),

  getOutline: (slug: string) => request<Outline>(`${p(slug)}/outline`),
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
  createSetup: (slug: string, data: Partial<SetupInput>) =>
    request<Setup>(`${p(slug)}/setups`, json('POST', data)),
  updateSetup: (slug: string, id: number, data: Partial<SetupInput>) =>
    request<Setup>(`${p(slug)}/setups/${id}`, json('PATCH', data)),
  deleteSetup: (slug: string, id: number) =>
    request<void>(`${p(slug)}/setups/${id}`, { method: 'DELETE' }),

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
    return api.streamChapter(`${p(slug)}/chapters/${n}/draft`, { feedback }, onEvent, signal)
  },

  /** Claude fixes a logic error from the whole-book check (same events as streamDraft). */
  streamFix(slug: string, n: number, issueId: number, onEvent: (event: DraftEvent) => void, signal?: AbortSignal) {
    return api.streamChapter(`${p(slug)}/chapters/${n}/issues/${issueId}/fix`, {}, onEvent, signal)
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
    await api.streamChapterOnce(url, body, handle, signal, budgetConfirmed)
    if (retry) await api.streamChapter(url, body, onEvent, signal, true)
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

  checkChapter: (slug: string, n: number) =>
    request<CheckReport>(`${p(slug)}/chapters/${n}/check`, { method: 'POST' }),
  addDictionaryWord: (slug: string, word: string) =>
    request<string[]>(`${p(slug)}/dictionary`, json('POST', { word })),
  ignoreIssue: (slug: string, rule_id: string, text: string) =>
    request<void>(`${p(slug)}/ignored-issues`, json('POST', { rule_id, text })),
  getCraft: (slug: string, n: number) => request<CraftOverview>(`${p(slug)}/chapters/${n}/craft`),
  runCraftReview: (slug: string, n: number) =>
    request<CraftOverview>(`${p(slug)}/chapters/${n}/craft/review`, { method: 'POST' }),
  getAutopilotSettings: (slug: string) => request<AutopilotSettings>(`${p(slug)}/autopilot/settings`),
  saveAutopilotSettings: (slug: string, data: AutopilotSettings) =>
    request<AutopilotSettings>(`${p(slug)}/autopilot/settings`, json('PUT', data)),
  getAutopilot: (slug: string, n: number) => request<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot`),
  estimateAutopilot: (slug: string, n: number) =>
    request<AutopilotEstimate>(`${p(slug)}/chapters/${n}/autopilot/estimate`),
  startAutopilot: (slug: string, n: number) =>
    request<AutopilotRun>(`${p(slug)}/chapters/${n}/autopilot`, { method: 'POST' }),
  cancelAutopilot: (slug: string, n: number) =>
    request<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot/cancel`, { method: 'POST' }),

  getBookReview: (slug: string) => request<BookReport | null>(`${p(slug)}/book/review`),
  runBookReview: (slug: string, continuity: boolean) =>
    request<BookReport>(`${p(slug)}/book/review`, json('POST', { continuity })),
  getPreflight: (slug: string) => request<Preflight>(`${p(slug)}/book/preflight`),
  async exportBook(slug: string, fmt: ExportFormat): Promise<{ blob: Blob; filename: string }> {
    let response: Response
    try {
      response = await fetch(`${p(slug)}/book/export/${fmt}`, { method: 'POST' })
    } catch {
      throw new ApiError('network')
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      const detail = body?.detail
      throw detail?.code ? new ApiError(detail.code, detail.params ?? {}) : new ApiError('unknown')
    }
    const disposition = response.headers.get('content-disposition') ?? ''
    const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
    return { blob: await response.blob(), filename: decodeURIComponent(match?.[1] ?? `book.${fmt}`) }
  },

  createTranslation: (slug: string) =>
    request<Project>(`${p(slug)}/translations`, { method: 'POST' }),
  getTranslationOf: (slug: string) => request<Project | null>(`${p(slug)}/translations`),
  translationOverview: (slug: string) => request<TranslationOverview>(`${p(slug)}/translation`),
  generateGlossary: (slug: string) =>
    request<GlossaryEntry[]>(`${p(slug)}/translation/glossary`, { method: 'POST' }),
  updateGlossary: (slug: string, id: number, data: Partial<GlossaryEntry>) =>
    request<GlossaryEntry>(`${p(slug)}/translation/glossary/${id}`, json('PATCH', data)),
  confirmGlossary: (slug: string) =>
    request<GlossaryEntry[]>(`${p(slug)}/translation/glossary/confirm`, { method: 'POST' }),
  startTranslation: (slug: string) =>
    request<TranslationJob>(`${p(slug)}/translation/start`, { method: 'POST' }),
  pollTranslation: (slug: string) => request<TranslationJob | null>(`${p(slug)}/translation/job`),
  sourceText: (slug: string, n: number) =>
    request<{ number: number; title: string; content: string }>(`${p(slug)}/translation/chapters/${n}/source`),
  retranslate: (slug: string, n: number, feedback: string) =>
    request<ChapterDetail>(`${p(slug)}/translation/chapters/${n}/retranslate`, json('POST', { feedback })),

  listRules: (language?: BookLanguage) =>
    request<LearnedRule[]>(`/api/learning/rules${language ? `?language=${language}` : ''}`),
  createRule: (data: { language: BookLanguage; text: string; genre?: Genre | null }) =>
    request<LearnedRule>('/api/learning/rules', json('POST', data)),
  updateRule: (id: number, data: { text?: string; status?: RuleStatus; genre?: Genre | 'general' }) =>
    request<LearnedRule>(`/api/learning/rules/${id}`, json('PATCH', data)),
  deleteRule: (id: number) => request<void>(`/api/learning/rules/${id}`, { method: 'DELETE' }),
  learningRuns: () => request<LearningRun[]>('/api/learning/runs'),

  styleModelStatus: (language: BookLanguage, genre: Genre) =>
    request<StyleModelStatus>(`/api/style-model/${language}/${genre}`),
  startNeutralize: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/neutralize`, { method: 'POST' }),
  pollNeutralize: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/job`),
  exportStyleData: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/export`, { method: 'POST' }),
  styleScore: (slug: string, n: number) =>
    request<ParagraphScore[]>(`${p(slug)}/chapters/${n}/style-score`, { method: 'POST' }),
  styleRewrite: (slug: string, text: string) =>
    request<{ original: string; text: string }>(`${p(slug)}/style-rewrite`, json('POST', { text })),

  listEntities: (slug: string) => request<Entity[]>(`${p(slug)}/bible`),
  createEntity: (slug: string, data: EntityInput) =>
    request<Entity>(`${p(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<EntityInput>) =>
    request<Entity>(`${p(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    request<void>(`${p(slug)}/bible/${id}`, { method: 'DELETE' }),
  bibleFromScript: (slug: string) =>
    request<AdoptResult>(`${p(slug)}/bible/from-script`, { method: 'POST' }),
  getScriptTimeline: (slug: string) => request<ScriptTimeline>(`${p(slug)}/script-timeline`),
  saveScriptTimeline: (slug: string, events: ScriptEventInput[]) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline`, json('PUT', { events })),
  generateScriptTimeline: (slug: string) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline/generate`, { method: 'POST' }),
  confirmScriptTimeline: (slug: string) =>
    request<ScriptTimeline>(`${p(slug)}/script-timeline/confirm`, { method: 'POST' }),

  // M12: timeline and state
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
  getMarketing: (slug: string) => request<MarketingOverview>(`${p(slug)}/marketing`),
  saveMarketing: (slug: string, data: MarketingUpdate) =>
    request<MarketingOverview>(`${p(slug)}/marketing`, json('PUT', data)),
  generateMarketing: (slug: string, fields: MarketingField[], feedback = '') =>
    request<MarketingOverview>(`${p(slug)}/marketing/generate`, json('POST', { fields, feedback })),
  overallCosts: () => request<OverallUsage>('/api/costs'),
  getPricing: () => request<Pricing>('/api/costs/pricing'),
  savePricing: (data: Pricing) => request<Pricing>('/api/costs/pricing', json('PUT', data)),
  resetPricing: () => request<Pricing>('/api/costs/pricing', { method: 'DELETE' }),
  projectCosts: (slug: string) => request<ProjectUsage>(`${p(slug)}/costs`),
  setBudget: (slug: string, limit_usd: number | null) =>
    request<Budget>(`${p(slug)}/costs/budget`, json('PUT', { limit_usd })),
  estimateCost: (slug: string, action: CostAction, chapter?: number) =>
    request<CostEstimate>(
      `${p(slug)}/costs/estimate?action=${action}${chapter ? `&chapter=${chapter}` : ''}`,
    ),
}
