import { request, json, p, post, type Body, type Model } from './api'
import type { ServerJob } from './jobsApi'

// Content notes and age recommendation of the book.
// Types come from the generated OpenAPI schema (see api.ts).

export type ContentNotes = Model<'ContentNotes'>
export type ChapterNotes = Model<'ChapterNotes'>
export type ContentCategory = ContentNotes['age_reasons'][number]
export type ContentNotesUpdate = Body<'ContentNotesUpdate'>
export const CONTENT_CATEGORIES = [
  'violence',
  'sexual',
  'language',
  'substances',
  'self_harm',
  'abuse',
  'death',
  'horror',
  'discrimination',
] as const satisfies readonly ContentCategory[]

export const contentNotesApi = {
  get: (slug: string) => request<ContentNotes>(`${p(slug)}/content-notes`),
  update: (slug: string, data: ContentNotesUpdate) =>
    request<ContentNotes>(`${p(slug)}/content-notes`, json('PUT', data)),
  startJob: (slug: string) => post<ServerJob>(`${p(slug)}/content-notes/job`),
  job: (slug: string) => request<ServerJob | null>(`${p(slug)}/content-notes/job`),
  cancelJob: (slug: string) => post<ServerJob>(`${p(slug)}/content-notes/job/cancel`),
}
