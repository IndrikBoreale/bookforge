import { request, json, p, type Model } from './api'

// Context sync and style templates (M10).
// Types come from the generated OpenAPI schema (see api.ts).

export type SyncStatus = Model<'SyncStatus'>
export type SyncResult = Model<'SyncResult'>
export type StyleTemplate = Model<'StyleTemplate'>

export const syncApi = {
  syncStatus: () => request<SyncStatus>('/api/sync'),
  syncPull: () => request<SyncResult>('/api/sync/pull', { method: 'POST' }),
  syncPush: () => request<SyncResult>('/api/sync/push', { method: 'POST' }),
  listTemplates: () => request<StyleTemplate[]>('/api/style-templates'),
  deleteTemplate: (id: string) =>
    request<void>(`/api/style-templates/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  saveTemplate: (slug: string, name: string) =>
    request<StyleTemplate>(`${p(slug)}/style-template`, json('POST', { name })),
}
