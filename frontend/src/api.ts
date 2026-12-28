import type { components } from './api.gen'
import { costsMayHaveChanged } from './costUpdates'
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
/** Genre groups of the genre select (`<optgroup>`), in display order. */
export const GENRE_GROUPS = {
  speculative: ['fantasy', 'scifi'],
  suspense: ['crime', 'thriller', 'horror', 'adventure'],
  romance: ['romance', 'feelgood', 'humor'],
  literary: ['drama', 'historical', 'youth'],
} as const satisfies Record<string, readonly Genre[]>
export const GENRES: readonly Genre[] = Object.values(GENRE_GROUPS).flat()
type UngroupedGenre = Exclude<Genre, (typeof GENRE_GROUPS)[keyof typeof GENRE_GROUPS][number]>
/** Fails to compile when a backend genre is missing from GENRE_GROUPS. */
export const ALL_GENRES_GROUPED: [UngroupedGenre] extends [never] ? true : UngroupedGenre = true
/** The local style model exists per family of related genres, not per genre (M9.2). */
export type StyleFamily = NonNullable<Model<'GenreEntry'>['style_family']>
/** In port order (8020, 8021, ...), see `config.py`. */
export const STYLE_FAMILIES = [
  'fantasy',
  'scifi',
  'suspense',
  'romance',
  'literary',
  'light',
] as const satisfies readonly StyleFamily[]
type MissingFamily = Exclude<StyleFamily, (typeof STYLE_FAMILIES)[number]>
/** Fails to compile when a backend style family is missing from STYLE_FAMILIES. */
export const ALL_FAMILIES_LISTED: [MissingFamily] extends [never] ? true : MissingFamily = true
export type SharedField = Project['series_overrides'][number]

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

/** The error `{code, params}` that a job or run has stored; the API schema leaves its fields open. */
export function storedError(error: Record<string, unknown>): ApiError {
  return new ApiError(error.code as string, (error.params ?? {}) as Record<string, unknown>)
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
  try {
    const response = await fetchOrThrow(path, init)
    if (response.status === 204) return undefined as T
    return (await response.json().catch(() => null)) as T
  } finally {
    // Also after an error: an answer of Claude that cannot be used was paid for
    if ((init?.method ?? 'GET') !== 'GET') costsMayHaveChanged()
  }
}

/** `fetch` that throws `ApiError('network')` when the backend is unreachable and `throwApiError` on an error status. */
export async function fetchOrThrow(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError('network')
  }
  if (!response.ok) await throwApiError(response)
  return response
}

/** Turns an error response into `ApiError`: the backend's `{code, params}`, `validation` for 422, else `unknown`. */
export async function throwApiError(response: Response): Promise<never> {
  const body = await response.json().catch(() => null)
  const detail = body?.detail
  if (detail && typeof detail === 'object' && 'code' in detail) {
    throw new ApiError(detail.code, detail.params ?? {})
  }
  throw new ApiError(response.status === 422 ? 'validation' : 'unknown')
}

/** Reads a server-sent event stream (`data: <json>` blocks) and calls `onEvent` for each event. */
export async function readSse<T>(response: Response, onEvent: (event: T) => void, maxSilence?: number): Promise<void> {
  if (!response.body) throw new ApiError('unknown')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await readChunk(reader, maxSilence)
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, idx)
        buffer = buffer.slice(idx + 2)
        if (block.startsWith('data: ')) onEvent(JSON.parse(block.slice(6)) as T)
      }
    }
  } finally {
    costsMayHaveChanged()
  }
}

/** POST that returns a file; filename from Content-Disposition. */
export async function download(path: string, fallback: string): Promise<{ blob: Blob; filename: string }> {
  const response = await fetchOrThrow(path, { method: 'POST' })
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

/** POST with an optional JSON body. */
export const post = <T>(path: string, data?: unknown) =>
  request<T>(path, data === undefined ? { method: 'POST' } : json('POST', data))

/** DELETE without a body. */
export const del = (path: string) => request<void>(path, { method: 'DELETE' })

/** POST of a multipart form: each value is a string, a file or a list of files. */
export function upload<T>(path: string, fields: Record<string, string | File | File[]>) {
  const form = new FormData()
  for (const [name, value] of Object.entries(fields)) {
    for (const item of Array.isArray(value) ? value : [value]) form.append(name, item)
  }
  return request<T>(path, { method: 'POST', body: form })
}

/** Base URL of a project's routes. */
export const p = (slug: string) => `/api/projects/${encodeURIComponent(slug)}`

/** The next chunk; an error if none comes for `maxSilence` ms. */
async function readChunk(reader: ReadableStreamDefaultReader<Uint8Array>, maxSilence?: number) {
  if (!maxSilence) return reader.read()
  let timer: ReturnType<typeof setTimeout> | undefined
  const silence = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reader.cancel().catch(() => undefined)
      reject(new ApiError('network'))
    }, maxSilence)
  })
  try {
    return await Promise.race([reader.read(), silence])
  } finally {
    clearTimeout(timer)
  }
}
