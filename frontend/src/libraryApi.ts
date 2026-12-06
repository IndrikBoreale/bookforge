import { request, json, upload, type Genre, type Model } from './api'

// Reference library (M2).
// Types come from the generated OpenAPI schema (see api.ts).

export type LibraryItem = Model<'LibraryItem'>
export type LibraryKind = LibraryItem['kind']
export type TextMetrics = Model<'TextMetrics'>
export type LibraryItemDetail = Model<'LibraryItemDetail'>
export type AggregatedMetrics = Model<'AggregatedMetrics'>

export const libraryApi = {
  listLibrary: () => request<LibraryItem[]>('/api/library'),
  uploadLibrary: (files: File[], kind: LibraryKind) => upload<LibraryItem[]>('/api/library', { files, kind }),
  getLibraryItem: (id: number) => request<LibraryItemDetail>(`/api/library/${id}`),
  updateLibraryItem: (id: number, data: Partial<Omit<LibraryItem, 'genre'>> & { genre?: Genre | 'both' }) =>
    request<LibraryItem>(`/api/library/${id}`, json('PATCH', data)),
  reindexLibraryItem: (id: number) =>
    request<LibraryItem>(`/api/library/${id}/reindex`, { method: 'POST' }),
  deleteLibraryItem: (id: number) =>
    request<void>(`/api/library/${id}`, { method: 'DELETE' }),
}

/** Books are still being indexed. */
export const isIndexing = (items: LibraryItem[]) => items.some((i) => i.index_status === 'pending')
