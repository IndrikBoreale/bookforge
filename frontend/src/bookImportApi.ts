import { p, post, request, upload, type Model, type Project } from './api'

// Types come from the generated OpenAPI schema (see api.ts).
export type ImportStatus = Model<'ImportStatus'>

export const bookImportApi = {
  /** Import a finished book (EPUB, PDF, Markdown, text) as the series' next volume. */
  importVolume: (series: string, file: File, title: string) =>
    upload<Project>(`/api/series/${encodeURIComponent(series)}/volumes/import`, { file, title }),
  status: (slug: string) => request<ImportStatus>(`${p(slug)}/import`),
  resume: (slug: string) => post<ImportStatus>(`${p(slug)}/import/resume`),
}

export const isImportRunning = (status: ImportStatus) => status.running
