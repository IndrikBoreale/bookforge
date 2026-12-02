import { request, json, type Genre, type Model } from './api'

// Reference library (M2).
// Types come from the generated OpenAPI schema (see api.ts).

export type LibraryItem = Model<'LibraryItem'>
export type LibraryKind = LibraryItem['kind']
export type IndexStatus = LibraryItem['index_status']
export type TextMetrics = Model<'TextMetrics'>
export type LibraryItemDetail = Model<'LibraryItemDetail'>
export type AggregatedMetrics = Model<'AggregatedMetrics'>

export const libraryApi = {
  listLibrary: () => request<LibraryItem[]>('/api/library'),
  uploadLibrary: (files: File[], kind: LibraryKind) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    form.append('kind', kind)
    return request<LibraryItem[]>('/api/library', { method: 'POST', body: form })
  },
  getLibraryItem: (id: number) => request<LibraryItemDetail>(`/api/library/${id}`),
  updateLibraryItem: (id: number, data: Partial<Omit<LibraryItem, 'genre'>> & { genre?: Genre | 'both' }) =>
    request<LibraryItem>(`/api/library/${id}`, json('PATCH', data)),
  reindexLibraryItem: (id: number) =>
    request<LibraryItem>(`/api/library/${id}/reindex`, { method: 'POST' }),
  deleteLibraryItem: (id: number) =>
    request<void>(`/api/library/${id}`, { method: 'DELETE' }),
}
