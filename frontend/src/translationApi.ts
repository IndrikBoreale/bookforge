import { request, json, p, type Model, type Project, post } from './api'
import { type ChapterDetail } from './chaptersApi'

// Translation (M6).
// Types come from the generated OpenAPI schema (see api.ts).

export type GlossaryEntry = Model<'GlossaryEntry'>
export type TranslationJob = Model<'TranslationJob'>
export type TranslationOverview = Model<'TranslationOverview'>

export const translationApi = {
  createTranslation: (slug: string) =>
    post<Project>(`${p(slug)}/translations`),
  getTranslationOf: (slug: string) => request<Project | null>(`${p(slug)}/translations`),
  translationOverview: (slug: string) => request<TranslationOverview>(`${p(slug)}/translation`),
  generateGlossary: (slug: string) =>
    post<GlossaryEntry[]>(`${p(slug)}/translation/glossary`),
  updateGlossary: (slug: string, id: number, data: Partial<GlossaryEntry>) =>
    request<GlossaryEntry>(`${p(slug)}/translation/glossary/${id}`, json('PATCH', data)),
  confirmGlossary: (slug: string) =>
    post<GlossaryEntry[]>(`${p(slug)}/translation/glossary/confirm`),
  startTranslation: (slug: string) =>
    post<TranslationJob>(`${p(slug)}/translation/start`),
  pollTranslation: (slug: string) => request<TranslationJob | null>(`${p(slug)}/translation/job`),
  sourceText: (slug: string, n: number) =>
    request<{ number: number; title: string; content: string }>(`${p(slug)}/translation/chapters/${n}/source`),
  retranslate: (slug: string, n: number, feedback: string) =>
    request<ChapterDetail>(`${p(slug)}/translation/chapters/${n}/retranslate`, json('POST', { feedback })),
}

export const isTranslationRunning = (job?: TranslationJob | null) => job?.status === 'in_progress'
