import { p, post, request, upload, type Body, type Model, type Project } from './api'

// Types come from the generated OpenAPI schema (see api.ts).
export type ImportStatus = Model<'ImportStatus'>
export type ImportReview = Model<'ImportReview'>
export type ReviewEntry = ImportReview['entries'][number]
export type ReviewDecision = Body<'ReviewDecision'>
export type ReviewResult = Model<'ReviewResult'>

export const bookImportApi = {
  /** Import a finished book (EPUB, PDF, Markdown, text) as the series' next volume. */
  importVolume: (series: string, file: File, title: string) =>
    upload<Project>(`/api/series/${encodeURIComponent(series)}/volumes/import`, { file, title }),
  status: (slug: string) => request<ImportStatus>(`${p(slug)}/import`),
  resume: (slug: string) => post<ImportStatus>(`${p(slug)}/import/resume`),
  review: (slug: string) => request<ImportReview>(`${p(slug)}/import/review`),
  /** Claude merges the entries of the whole book, in the background. */
  analyse: (slug: string) => post<ImportReview>(`${p(slug)}/import/analyse`),
  /** Accepts and rejects the proposals of the import; can be repeated. */
  applyReview: (slug: string, decision: ReviewDecision) => post<ReviewResult>(`${p(slug)}/import/review/apply`, decision),
}

export const isImportRunning = (status: ImportStatus) => status.running
export const isReviewRunning = (review: ImportReview) => review.running
