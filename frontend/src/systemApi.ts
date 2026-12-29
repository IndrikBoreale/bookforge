import { request, type BookLanguage, type StyleFamily } from './api'

// System status (health check).
// Types come from the generated OpenAPI schema (see api.ts).

export type Health = {
  status: string
  version: string
  api_key_configured: boolean
  data_dir: string
  default_book_language: BookLanguage
  languagetool: 'ok' | 'unavailable'
  style_model: 'ok' | 'unavailable'
  style_models: Record<StyleFamily, 'ok' | 'unavailable'>
  /** Folders of books whose project.yaml cannot be read; the list of projects leaves them out */
  unreadable_projects: string[]
}

export const systemApi = {
  health: () => request<Health>('/api/health'),
}
