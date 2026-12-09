import { download, request, json, p, type Model, post } from './api'
import type { ServerJob } from './jobsApi'

// Book review and export (M5).
// Types come from the generated OpenAPI schema (see api.ts).

/** The backend stores `continuity_error` as a plain dict; it always holds an error `{code, params}`. */
export type BookReport = Omit<Model<'BookReport'>, 'continuity_error'> & {
  continuity_error: { code: string; params?: Record<string, unknown> } | null
}
export type PreflightItem = Model<'PreflightItem'>
export type Preflight = Model<'Preflight'>
export type ExportFormat = 'docx' | 'epub' | 'md' | 'pdf'
export type PrintInfo = Model<'PrintInfo'>

export const bookApi = {
  getBookReview: (slug: string) => request<BookReport | null>(`${p(slug)}/book/review`),
  runBookReview: (slug: string, continuity: boolean) =>
    request<BookReport>(`${p(slug)}/book/review`, json('POST', { continuity })),
  /** M27: the review as a background job with progress; the report is stored as before */
  startReviewJob: (slug: string, continuity: boolean, batch = false) =>
    request<ServerJob>(`${p(slug)}/book/review/job`, json('POST', { continuity, batch })),
  reviewJob: (slug: string) => request<ServerJob | null>(`${p(slug)}/book/review/job`),
  cancelReviewJob: (slug: string) => post<ServerJob>(`${p(slug)}/book/review/job/cancel`),
  getPreflight: (slug: string) => request<Preflight>(`${p(slug)}/book/preflight`),
  exportBook: (slug: string, fmt: ExportFormat) => download(`${p(slug)}/book/export/${fmt}`, `book.${fmt}`),
  /** Page count, spine width and warnings of the last paperback PDF */
  printInfo: (slug: string) => request<PrintInfo | null>(`${p(slug)}/book/print`),
}
