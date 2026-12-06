import { request, json, p, type Model, post, del } from './api'

// Context sync and style templates (M10).
// Types come from the generated OpenAPI schema (see api.ts).

export type SyncStatus = Model<'SyncStatus'>
export type SyncResult = Model<'SyncResult'>
export type StyleTemplate = Model<'StyleTemplate'>

export const syncApi = {
  syncStatus: () => request<SyncStatus>('/api/sync'),
  syncPull: () => post<SyncResult>('/api/sync/pull'),
  syncPush: () => post<SyncResult>('/api/sync/push'),
  listTemplates: () => request<StyleTemplate[]>('/api/style-templates'),
  deleteTemplate: (id: string) =>
    del(`/api/style-templates/${encodeURIComponent(id)}`),
  saveTemplate: (slug: string, name: string) =>
    request<StyleTemplate>(`${p(slug)}/style-template`, json('POST', { name })),
}
