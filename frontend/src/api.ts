import i18n from './i18n'

export type BookLanguage = 'de' | 'en'
export const GENRES = ['fantasy', 'scifi'] as const
export type Genre = (typeof GENRES)[number]
export type Anglicisms = 'low' | 'medium' | 'high'

export type GenreSettings = {
  subgenre: string | null
  anglicisms: Anglicisms
  info_dump_words: number
  disabled: string[]
  custom: string[]
  extra_subgenres: Record<string, string>
}

export type GenreInfo = {
  genre: Genre
  language: BookLanguage
  label: string
  subgenres: { id: string; label: string; tone: string }[]
  guidelines: { id: string; text: string }[]
  review_criteria: { id: string; text: string }[]
  bible_hints: string[]
  language_notes: string[]
  anglicisms: Record<Anglicisms, string>
}

export type StyleTargets = {
  sentence_length_target: number
  sentence_length_max: number
  chapter_words: number
}

export type StyleSource = { item_id: number; weight: number | null }

export type StyleProfile = {
  sources: StyleSource[]
  preferred_words: string[]
  forbidden_words: string[]
  guideline: string
  guideline_generated_at: string | null
}

export type BookInfo = {
  author: string
  subtitle: string
  copyright_year: number | null
  imprint: string
  acknowledgements: string
  about_author: string
}

export type Finding = {
  category: 'contradiction' | 'timeline' | 'knowledge' | 'open_thread' | 'name' | 'earlier_volume'
  severity: 'high' | 'medium' | 'low'
  chapters: number[]
  quote: string
  explanation: string
  suggestion: string
}

export type BookReport = {
  created_at: string
  chapters: number[]
  continuity: Finding[] | null
  continuity_error: { code: string; params?: Record<string, unknown> } | null
  languagetool: 'ok' | 'unavailable'
  checks: { number: number; title: string; counts: Record<string, number>; total: number }[]
  drift: {
    number: number
    title: string
    words: number
    sentence_length_mean: number
    dialogue_ratio: number
    flags: string[]
  }[]
  book_means: Record<string, number>
  repetitions: { phrase: string; total: number; chapters: number[]; continues: boolean }[]
  plan?: PlanStatus | null
}

export type PreflightItem = { severity: 'error' | 'warning'; code: string; params: Record<string, unknown> }
export type Preflight = { ok: boolean; items: PreflightItem[]; chapters: number; words: number }
export type ExportFormat = 'docx' | 'epub' | 'md'

export const MARKETING_FIELDS = ['blurb', 'tagline', 'keywords', 'categories', 'author_bio', 'excerpt'] as const
export type MarketingField = (typeof MARKETING_FIELDS)[number]
export type BlurbPlacement = 'none' | 'front' | 'back'
export type CategorySuggestion = { path: string; reason: string }
export type MarketingTexts = {
  blurb: string
  tagline: string
  keywords: string[]
  categories: CategorySuggestion[]
  author_bio: string
  excerpt: string
  excerpt_chapter: number | null
  blurb_in_export: BlurbPlacement
  generated_at: Partial<Record<MarketingField, string>>
  updated_at: string | null
}
export type MarketingIssue = { code: string; params: Record<string, unknown> }
export type MarketingOverview = {
  texts: MarketingTexts
  issues: Partial<Record<MarketingField, MarketingIssue[]>>
  language: BookLanguage
  marketplace: string
  limits: { description: number; keyword: number; keywords: number; categories: number; tagline: number }
  blurb_length: number
  has_summaries: boolean
  has_text: boolean
}
export type MarketingUpdate = Partial<
  Pick<MarketingTexts, 'blurb' | 'tagline' | 'keywords' | 'categories' | 'author_bio' | 'excerpt' | 'blurb_in_export'>
>

export type GlossaryEntry = {
  source_id: number
  type: EntityType
  source_name: string
  source_aliases: string[]
  name: string
  aliases: string[]
  description: string
  keep: boolean
  reason: string
  status: 'proposed' | 'confirmed'
  target_entity_id: number | null
}

export type TranslationJob = {
  id: number
  batch_id: string
  status: 'in_progress' | 'ended'
  chapters: Record<string, 'pending' | 'done' | 'failed'>
  errors: Record<string, string>
  counts: Record<string, number>
  created_at: string
  finished_at: string | null
}

export type TranslationOverview = {
  source: string
  source_title: string
  glossary: GlossaryEntry[]
  job: TranslationJob | null
  source_chapters: number[]
}

export type Project = {
  slug: string
  title: string
  language: BookLanguage
  genre: Genre | null
  extra_genres: Genre[]
  genre_settings: GenreSettings
  description: string
  style: StyleTargets
  naming_rules: string[]
  style_profile: StyleProfile
  dictionary: string[]
  book: BookInfo
  translation_of: string | null
  series: string | null
  volume: number | null
  series_overrides: SharedField[]
  created_at: string
  updated_at: string
}

export const SHARED_FIELDS = ['extra_genres', 'genre_settings', 'style', 'style_profile', 'naming_rules'] as const
export type SharedField = (typeof SHARED_FIELDS)[number]

export type ScriptFile = { name: string; size: number; updated_at: string }

export type ScriptReviewStatus = 'no_script' | 'not_analyzed' | 'stale' | 'needs_resolution' | 'ready'
export type ContradictionStatus = 'open' | 'resolved' | 'dismissed'

export type Contradiction = {
  id: string
  topic: string
  explanation: string
  passages: { file: string; quote: string }[]
  options: string[]
  status: ContradictionStatus
  resolution: string
  resolved_at: string | null
}

export type ScriptExtraction = {
  summary: string
  entities: { type: EntityType; name: string; aliases: string[]; description: string; in_bible: boolean }[]
  plot_points: string[]
  timeline: string[]
  world_rules: string[]
  open_questions: string[]
}

export type ScriptDecision = { id: string; topic: string; resolution: string; created_at: string }

export type ScriptReview = {
  status: ScriptReviewStatus
  open_count: number
  analysis: {
    fingerprint: string
    files: string[]
    analyzed_at: string
    extraction: ScriptExtraction
    contradictions: Contradiction[]
  } | null
  decisions: ScriptDecision[]
}

export const ENTITY_TYPES = ['character', 'place', 'organization', 'item', 'term'] as const
export type EntityType = (typeof ENTITY_TYPES)[number]
export type EntityStatus = 'proposed' | 'confirmed'

export type Entity = {
  id: number
  type: EntityType
  name: string
  aliases: string[]
  description: string
  attributes: Record<string, string>
  first_chapter: number | null
  status: EntityStatus
  created_at: string
  updated_at: string
}

export type EntityInput = Omit<Entity, 'id' | 'created_at' | 'updated_at'>

export type LibraryKind = 'own' | 'reference'
export type IndexStatus = 'pending' | 'ready' | 'failed' | 'unavailable'

export type LibraryItem = {
  id: number
  title: string
  author: string
  kind: LibraryKind
  language: BookLanguage
  genre: Genre | null
  weight: number
  filename: string
  word_count: number
  index_status: IndexStatus
  created_at: string
  source_project: string | null
}

export type TextMetrics = {
  word_count: number
  sentence_count: number
  paragraph_count: number
  sentence_length_mean: number
  sentence_length_median: number
  sentence_length_p90: number
  sentence_length_histogram: Record<string, number>
  paragraph_length_mean: number
  dialogue_ratio: number
  lexical_variety: number
  top_words: [string, number][]
  top_phrases: [string, number][]
  top_sentence_starts: [string, number][]
}

export type LibraryItemDetail = LibraryItem & { metrics: TextMetrics | null; excerpt: string }

export type AggregatedMetrics = {
  sources: number
  word_count: number
  sentence_length_mean: number
  sentence_length_median: number
  sentence_length_p90: number
  paragraph_length_mean: number
  dialogue_ratio: number
  lexical_variety: number
  top_words: [string, number][]
  suggested_sentence_target: number
  suggested_sentence_max: number
}

export type StyleOverview = {
  profile: StyleProfile
  sources: { item: LibraryItem; weight: number }[]
  aggregated: AggregatedMetrics | null
  targets: StyleTargets
}

export type ChapterStatus = 'planned' | 'draft' | 'approved'
export type VersionKind = 'generated' | 'regenerated' | 'edited' | 'translated' | 'passage'

export type Chapter = {
  number: number
  title: string
  brief: string
  beats: string
  status: ChapterStatus
  summary: string
  word_count: number
  version_count: number
  created_at: string
  updated_at: string
  approved_at: string | null
}

export type VersionInfo = {
  version: number
  kind: VersionKind
  feedback: string
  word_count: number
  created_at: string
}

export type ChapterDetail = Chapter & {
  content: string
  versions: VersionInfo[]
  proposed_entities: Entity[]
}

export type DiffSegment = { op: 'equal' | 'insert' | 'delete'; text: string }
export type DiffResult = {
  from_version: number | null
  to_version: number | null
  segments: DiffSegment[]
  added_words: number
  removed_words: number
}
export type DiffRequest = {
  from_version?: number | null
  to_version?: number | null
  from_text?: string | null
  to_text?: string | null
}
export type PassageRequest = { content: string; start: number; end: number; instruction: string }
export type PassageEvent =
  | { type: 'text'; text: string }
  | { type: 'done'; text: string }
  | { type: 'error'; code: string; params: Record<string, unknown> }

export type DraftEvent =
  | { type: 'text'; text: string }
  | { type: 'status'; code: string }
  | { type: 'done'; chapter: ChapterDetail; warning: { code: string; params: Record<string, unknown> } | null }
  | { type: 'error'; code: string; params: Record<string, unknown> }

export type IssueKind =
  | 'spelling'
  | 'grammar'
  | 'style'
  | 'typography'
  | 'sentence_length'
  | 'forbidden_word'
  | 'name'

export type Issue = {
  kind: IssueKind
  offset: number
  length: number
  text: string
  rule_id: string
  message_key: string | null
  message_params: Record<string, unknown>
  message: string
  replacements: string[]
}

export type CheckReport = {
  chapter: number
  content_hash: string
  languagetool: 'ok' | 'unavailable'
  issues: Issue[]
  counts: Partial<Record<IssueKind, number>>
  checked_at: string
}

export type RuleStatus = 'proposed' | 'active' | 'rejected'

export type LearnedRule = {
  id: number
  language: BookLanguage
  genre: Genre | null
  text: string
  status: RuleStatus
  evidence_count: number
  examples: { before: string; after: string }[]
  sources: string[]
  created_at: string
  updated_at: string
}

export type LearningRun = {
  id: number
  project: string
  chapter: number
  status: 'done' | 'skipped' | 'failed'
  changes: number
  new_rules: number
  updated_rules: number
  error: string | null
  created_at: string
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

export type Health = {
  status: string
  version: string
  api_key_configured: boolean
  data_dir: string
  languagetool: 'ok' | 'unavailable'
  style_model: 'ok' | 'unavailable'
  style_models: Record<Genre, 'ok' | 'unavailable'>
}

export type SyncStatus = {
  configured: boolean
  repo: string
  branch: string
  device: string
  state: 'idle' | 'busy'
  last_pull: string | null
  last_push: string | null
  last_error: string | null
  pending: number | null
}

export type SyncResult = { added: number; updated: number; deleted: number; pushed: boolean }

export type StyleTemplate = {
  id: string
  name: string
  language: BookLanguage
  missing: string[]
  updated_at: string
}

export type UsageTotals = {
  calls: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_write_tokens: number
  cost_usd: number
}
export type UsageRow = UsageTotals & { key: string }
export type Budget = {
  limit_usd: number | null
  spent_usd: number
  remaining_usd: number | null
  state: 'none' | 'ok' | 'warning' | 'exceeded'
}
export type ProjectUsage = {
  project: string
  total: UsageTotals
  by_action: UsageRow[]
  by_model: UsageRow[]
  chapters: (UsageTotals & { chapter: number; by_action: UsageRow[] })[]
  budget: Budget
}
export type OverallUsage = {
  total: UsageTotals
  by_action: UsageRow[]
  by_model: UsageRow[]
  by_project: UsageRow[]
}
export type ModelPrice = { input: number; output: number; cache_read: number; cache_write: number }
export type Pricing = { batch_discount: number; models: Record<string, ModelPrice> }
export type CostAction = 'review' | 'translation' | 'rewrite' | 'draft'
export type CostEstimate = {
  action: CostAction
  model: string
  batch: boolean
  calls: number
  input_tokens: number
  output_tokens: number
  cost_usd: number
  budget: Budget
  exceeds_budget: boolean
}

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

export type BackupReason = 'manual' | 'auto' | 'pre-restore'
export type BackupStats = { chapters: number; approved: number; versions: number; entities: number; words: number }
export type BackupManifest = {
  format_version: number
  app_version: string
  created_at: string
  reason: BackupReason
  device: string
  project: { slug: string; title: string; language: BookLanguage; genre: Genre | null; translation_of: string | null }
  stats: BackupStats
  series: { slug: string; title: string; volume: number; volumes: string[] } | null
}
export type ArchiveInfo = { manifest: BackupManifest; exists: boolean; suggested_slug: string }
export type Notice = { code: string; params: Record<string, unknown> }
export type RestoreResult = {
  project: Project
  replaced: boolean
  warnings: Notice[]
  safety_backup: string | null
}
export type BackupSettings = { enabled: boolean; folder: string; keep: number; resolved_folder: string }
export type BackupInfo = {
  name: string
  created_at: string
  reason: BackupReason
  size: number
  chapters: number
  approved: number
  words: number
}

// M11: book outline, plot threads, setups
export type OutlineEntryInput = { title: string; goal: string; events: string; pov: string; notes: string }
export type OutlineEntry = OutlineEntryInput & { number: number }
export type Outline = {
  entries: OutlineEntry[]
  target_chapters: number | null
  generated_at: string | null
  updated_at: string | null
}
export type ThreadStatus = 'opened' | 'developed' | 'resolved'
export const THREAD_STATUSES: ThreadStatus[] = ['opened', 'developed', 'resolved']
export type ThreadEvent = { chapter: number; kind: ThreadStatus; note: string; auto: boolean }
export type PlotThread = {
  id: number
  title: string
  description: string
  status: ThreadStatus
  events: ThreadEvent[]
  proposed: boolean
}
export type SetupStatus = 'planted' | 'paid_off' | 'dropped'
export const SETUP_STATUSES: SetupStatus[] = ['planted', 'paid_off', 'dropped']
export type Setup = {
  id: number
  description: string
  payoff: string
  planted_chapter: number | null
  payoff_chapter: number | null
  status: SetupStatus
  resolved_chapter: number | null
  thread_id: number | null
  proposed: boolean
}
export type SetupInput = Omit<Setup, 'id'>
export type PlanStatus = {
  open_threads: PlotThread[]
  open_setups: Setup[]
  overdue_setups: Setup[]
  missing_chapters: number[]
}
// M12: in-story timeline and per-chapter entity state
export const STATE_FIELDS = ['location', 'condition', 'knowledge', 'possessions', 'relationships', 'special'] as const
export type StateField = (typeof STATE_FIELDS)[number]
export type StateStatus = 'proposed' | 'confirmed'
export type StateFields = Record<StateField, string>
export type TimelineEntry = {
  chapter: number
  time_anchor: string
  duration: string
  events: string[]
  status: StateStatus
  updated_at: string
}
export type EntityState = StateFields & {
  id: number
  chapter: number
  entity_id: number
  status: StateStatus
  updated_at: string
}
export type ChapterTimeline = {
  number: number
  title: string
  chapter_status: ChapterStatus
  timeline: TimelineEntry | null
  states: EntityState[]
}
export type TimelineOverview = {
  chapters: ChapterTimeline[]
  entities: { id: number; type: EntityType; name: string }[]
}
export type MergedState = StateFields & {
  entity_id: number
  name: string
  type: EntityType
  since: Partial<Record<StateField, number>>
}
export type StateAsOf = { chapter: number; time_anchor: string; states: MergedState[] }
export type StateConflict = {
  category: 'knowledge' | 'location' | 'travel' | 'injury' | 'possession' | 'time' | 'other'
  severity: 'high' | 'medium' | 'low'
  entity: string
  quote: string
  explanation: string
  suggestion: string
}
export type StateCheckReport = { chapter: number; as_of: number; created_at: string; conflicts: StateConflict[] }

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

  /** Generate chapter text as a stream (server-sent events over POST). */
  async streamDraft(
    slug: string,
    n: number,
    feedback: string,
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
    await api.streamDraftOnce(slug, n, feedback, handle, signal, budgetConfirmed)
    if (retry) await api.streamDraft(slug, n, feedback, onEvent, signal, true)
  },

  async streamDraftOnce(
    slug: string,
    n: number,
    feedback: string,
    onEvent: (event: DraftEvent) => void,
    signal: AbortSignal | undefined,
    budgetConfirmed: boolean,
  ) {
    let response: Response
    try {
      const init = { ...json('POST', { feedback }), signal }
      response = await fetch(
        `${p(slug)}/chapters/${n}/draft`,
        budgetConfirmed ? withBudgetHeader(init) : init,
      )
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

// --- M17 editorial craft review ---

export type CraftMarkerKind = 'adverb' | 'filter_word' | 'repetition' | 'sentence_start' | 'pov'
export type Person = 'first' | 'third' | 'unknown'

export type CraftMarker = {
  kind: CraftMarkerKind
  offset: number
  length: number
  text: string
  message_key: string
  message_params: Record<string, unknown>
}

export type CraftScene = {
  index: number
  offset: number
  length: number
  word_count: number
  dialogue_ratio: number
  sentence_length_mean: number
  paragraph_count: number
  person: Person
  viewpoint: string | null
}

export type CraftSegment = {
  index: number
  offset: number
  word_count: number
  sentence_length_mean: number
  dialogue_ratio: number
  paragraph_length_mean: number
}

export type CraftMetrics = {
  word_count: number
  sentence_count: number
  paragraph_count: number
  dialogue_ratio: number
  sentence_length_mean: number
  sentence_length_p90: number
  sentence_length_histogram: Record<string, number>
  paragraph_length_mean: number
  lexical_variety: number
  adverbs_per_1000: number
  filter_words_per_1000: number
  repetitions_per_1000: number
  person: Person
  scenes: CraftScene[]
  segments: CraftSegment[]
  top_adverbs: [string, number][]
  top_filter_words: [string, number][]
  top_repetitions: [string, number][]
  markers: CraftMarker[]
}

export type CraftComparison = { key: string; value: number; profile: number | null; book: number | null }

export type SceneReview = {
  index: number
  tension: number
  pacing: 'slow' | 'balanced' | 'rushed'
  goal: string
  conflict: string
  outcome: string
  note: string
}

export type FindingCategory = 'tension' | 'show_tell' | 'pov' | 'pacing' | 'scene_goal' | 'dialogue' | 'genre' | 'other'

export type CraftFinding = {
  category: FindingCategory
  severity: 'low' | 'medium' | 'high'
  quote: string
  comment: string
  suggestion: string
  offset: number | null
  length: number
}

export type CraftReview = {
  chapter: number
  content_hash: string
  summary: string
  scenes: SceneReview[]
  findings: CraftFinding[]
  created_at: string
}

export type CraftOverview = {
  chapter: number
  content_hash: string
  metrics: CraftMetrics
  comparisons: CraftComparison[]
  book_chapters: number
  review: CraftReview | null
  review_stale: boolean
}
