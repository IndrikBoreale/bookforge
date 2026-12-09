import { request, json, p, type Body, type Model } from './api'

// Book-wide search and replace, and renaming a Story Bible entry everywhere.
// Types come from the generated OpenAPI schema (see api.ts).

export type SearchQuery = Body<'SearchQuery'>
export type SearchResult = Model<'SearchResult'>
export type SearchHit = Model<'SearchHit'>
export type ReplaceRequest = Body<'ReplaceRequest'>
export type ReplaceResult = Model<'ReplaceResult'>
export type RenameRequest = Body<'RenameRequest'>
export type RenameResult = Model<'RenameResult'>

export const searchApi = {
  search: (slug: string, data: SearchQuery) =>
    request<SearchResult>(`${p(slug)}/search`, json('POST', data)),
  replace: (slug: string, data: ReplaceRequest) =>
    request<ReplaceResult>(`${p(slug)}/search/replace`, json('POST', data)),
  rename: (slug: string, id: number, data: RenameRequest) =>
    request<RenameResult>(`${p(slug)}/bible/${id}/rename`, json('POST', data)),
}
