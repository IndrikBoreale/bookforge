import { request, json, p, type Model, type Project } from './api'
import { type ChapterDetail } from './chaptersApi'

// Translation (M6).
// Types come from the generated OpenAPI schema (see api.ts).

export type GlossaryEntry = Model<'GlossaryEntry'>
export type TranslationJob = Model<'TranslationJob'>
export type TranslationOverview = Model<'TranslationOverview'>

export const translationApi = {
  createTranslation: (slug: string) =>
    request<Project>(`${p(slug)}/translations`, { method: 'POST' }),
  getTranslationOf: (slug: string) => request<Project | null>(`${p(slug)}/translations`),
  translationOverview: (slug: string) => request<TranslationOverview>(`${p(slug)}/translation`),
  generateGlossary: (slug: string) =>
    request<GlossaryEntry[]>(`${p(slug)}/translation/glossary`, { method: 'POST' }),
  updateGlossary: (slug: string, id: number, data: Partial<GlossaryEntry>) =>
    request<GlossaryEntry>(`${p(slug)}/translation/glossary/${id}`, json('PATCH', data)),
  confirmGlossary: (slug: string) =>
    request<GlossaryEntry[]>(`${p(slug)}/translation/glossary/confirm`, { method: 'POST' }),
  startTranslation: (slug: string) =>
    request<TranslationJob>(`${p(slug)}/translation/start`, { method: 'POST' }),
  pollTranslation: (slug: string) => request<TranslationJob | null>(`${p(slug)}/translation/job`),
  sourceText: (slug: string, n: number) =>
    request<{ number: number; title: string; content: string }>(`${p(slug)}/translation/chapters/${n}/source`),
  retranslate: (slug: string, n: number, feedback: string) =>
    request<ChapterDetail>(`${p(slug)}/translation/chapters/${n}/retranslate`, json('POST', { feedback })),
}

export const isTranslationRunning = (job?: TranslationJob | null) => job?.status === 'in_progress'
