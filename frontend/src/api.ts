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
export type SharedField = Project['series_overrides'][number]
export const SHARED_FIELDS = [
  'extra_genres',
  'genre_settings',
  'style',
  'style_profile',
  'naming_rules',
] as const satisfies readonly SharedField[]

/** Header that confirms a Claude call although the project budget is used up (M13). */
const BUDGET_HEADER = 'X-BookForge-Budget-Confirmed'
export const BUDGET_EXCEEDED = 'costs.budget_exceeded'

export function confirmBudget(params: Record<string, unknown>): boolean {
  return window.confirm(i18n.t('costs.budgetConfirm', params))
}

export function withBudgetHeader(init?: RequestInit): RequestInit {
  const headers = new Headers(init?.headers)
  headers.set(BUDGET_HEADER, '1')
  return { ...init, headers }
}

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
export async function download(path: string, fallback: string): Promise<{ blob: Blob; filename: string }> {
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

/** Base URL of a project's routes. */
export const p = (slug: string) => `/api/projects/${encodeURIComponent(slug)}`
