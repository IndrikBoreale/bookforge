import { ApiError, request, json, p, type Model } from './api'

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
}
