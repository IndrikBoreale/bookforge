import { request, type BookLanguage, type Genre, type Model } from './api'

// Automatic style-model retraining (M22): adapter versions.
// Types come from the generated OpenAPI schema (see api.ts).
export type StyleModelVersion = Model<'StyleModelVersion'>
export type StyleModelVersions = Model<'StyleModelVersions'>

const base = (language: BookLanguage, genre: Genre) => `/api/style-model/${language}/${genre}`

export const retrainApi = {
  versions: (language: BookLanguage, genre: Genre) =>
    request<StyleModelVersions>(`${base(language, genre)}/versions`),
  activate: (language: BookLanguage, genre: Genre, version: string) =>
    request<StyleModelVersions>(`${base(language, genre)}/versions/${encodeURIComponent(version)}/activate`, {
      method: 'POST',
    }),
  rollback: (language: BookLanguage, genre: Genre) =>
    request<StyleModelVersions>(`${base(language, genre)}/rollback`, { method: 'POST' }),
}
