import { json, p, request, type Model, type Project } from './api'

// Suggested book info after an import or script upload.
// Types come from the generated OpenAPI schema (see api.ts).
export type PrefillSuggestions = Model<'PrefillSuggestions'>
export type PrefillField = Model<'PrefillAccept'>['fields'][number]

export const prefillApi = {
  get: (slug: string) => request<PrefillSuggestions | null>(`${p(slug)}/prefill`),
  accept: (slug: string, fields: PrefillField[]) =>
    request<Project>(`${p(slug)}/prefill/accept`, json('POST', { fields })),
  dismiss: (slug: string) => request<void>(`${p(slug)}/prefill`, { method: 'DELETE' }),
}
