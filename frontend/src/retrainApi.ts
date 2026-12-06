import { json, request, type BookLanguage, type StyleFamily as Genre, type Model } from './api'

// Automatic style-model retraining (M22): adapter versions and training runs.
// Types come from the generated OpenAPI schema (see api.ts).
export type StyleModelVersion = Model<'StyleModelVersion'>
export type StyleModelVersions = Model<'StyleModelVersions'>
export type StyleModelRun = Model<'StyleModelRun'>
export type RetrainStatus = Model<'RetrainStatus'>
export type RetrainSettings = Model<'RetrainSettings'>
export type RetrainRecommendation = Model<'RetrainRecommendation'>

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
  status: () => request<RetrainStatus>('/api/style-model/retrain'),
  start: (language: BookLanguage, genre: Genre) =>
    request<RetrainStatus>(`${base(language, genre)}/retrain`, { method: 'POST' }),
  cancel: () => request<RetrainStatus>('/api/style-model/retrain/cancel', { method: 'POST' }),
  history: (language: BookLanguage, genre: Genre) =>
    request<StyleModelRun[]>(`${base(language, genre)}/retrain/history`),
  settings: () => request<RetrainSettings>('/api/style-model/retrain-settings'),
  saveSettings: (settings: RetrainSettings) =>
    request<RetrainSettings>('/api/style-model/retrain-settings', json('PUT', settings)),
  recommendation: (language: BookLanguage, genre: Genre) =>
    request<RetrainRecommendation>(`${base(language, genre)}/retrain/recommendation`),
}

export const isRetrainRunning = (status: RetrainStatus) => !!status.run
