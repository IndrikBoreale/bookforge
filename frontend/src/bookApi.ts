import { download, request, json, p, type Model } from './api'

// Book review and export (M5).
// Types come from the generated OpenAPI schema (see api.ts).

export type Finding = Model<'app__book__review__Finding'>
/** The backend stores `continuity_error` as a plain dict; it always holds an error `{code, params}`. */
export type BookReport = Omit<Model<'BookReport'>, 'continuity_error'> & {
  continuity_error: { code: string; params?: Record<string, unknown> } | null
}
export type PreflightItem = Model<'PreflightItem'>
export type Preflight = Model<'Preflight'>
export type ExportFormat = 'docx' | 'epub' | 'md'

export const bookApi = {
  getBookReview: (slug: string) => request<BookReport | null>(`${p(slug)}/book/review`),
  runBookReview: (slug: string, continuity: boolean) =>
    request<BookReport>(`${p(slug)}/book/review`, json('POST', { continuity })),
  getPreflight: (slug: string) => request<Preflight>(`${p(slug)}/book/preflight`),
  exportBook: (slug: string, fmt: ExportFormat) => download(`${p(slug)}/book/export/${fmt}`, `book.${fmt}`),
}
