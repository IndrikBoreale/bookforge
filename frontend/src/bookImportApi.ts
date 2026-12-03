import { p, request, type Model, type Project } from './api'

// Types come from the generated OpenAPI schema (see api.ts).
export type ImportStatus = Model<'ImportStatus'>

export const bookImportApi = {
  /** Import a finished book (EPUB, PDF, Markdown, text) as the series' next volume. */
  importVolume: (series: string, file: File, title: string) => {
    const form = new FormData()
    form.append('file', file)
    form.append('title', title)
    return request<Project>(`/api/series/${encodeURIComponent(series)}/volumes/import`, {
      method: 'POST',
      body: form,
    })
  },
  status: (slug: string) => request<ImportStatus>(`${p(slug)}/import`),
  resume: (slug: string) => request<ImportStatus>(`${p(slug)}/import/resume`, { method: 'POST' }),
}
