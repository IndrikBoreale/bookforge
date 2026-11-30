export type BookLanguage = 'de' | 'en'

export type StyleTargets = {
  sentence_length_target: number
  sentence_length_max: number
}

export type Project = {
  slug: string
  title: string
  language: BookLanguage
  description: string
  style: StyleTargets
  naming_rules: string[]
  created_at: string
  updated_at: string
}

export type ScriptFile = { name: string; size: number; updated_at: string }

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

export type Health = {
  status: string
  version: string
  api_key_configured: boolean
  data_dir: string
}

/** Fehler vom Backend mit Message-Key, wird in der Oberfläche übersetzt. */
export class ApiError extends Error {
  code: string
  params: Record<string, unknown>
  constructor(code: string, params: Record<string, unknown> = {}) {
    super(code)
    this.code = code
    this.params = params
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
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

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})

const p = (slug: string) => `/api/projects/${encodeURIComponent(slug)}`

export const api = {
  health: () => request<Health>('/api/health'),
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (data: { title: string; language: BookLanguage; description?: string }) =>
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

  listEntities: (slug: string) => request<Entity[]>(`${p(slug)}/bible`),
  createEntity: (slug: string, data: EntityInput) =>
    request<Entity>(`${p(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<EntityInput>) =>
    request<Entity>(`${p(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    request<void>(`${p(slug)}/bible/${id}`, { method: 'DELETE' }),
}
