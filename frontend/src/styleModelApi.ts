import { request, json, p, type BookLanguage, type StyleFamily as Genre } from './api'

// Style model (M8).
// Types come from the generated OpenAPI schema (see api.ts).

export type StyleModelStatus = {
  language: BookLanguage
  genre: Genre
  server_url: string
  own_words: number
  chapter_words: number
  total_words: number
  readiness: 'too_little' | 'first_try' | 'good'
  sources: { item_id: number; title: string; words: number; from_chapters: boolean }[]
  passages: number
  new_passages: number
  correction_pairs: number
  neutral_pairs: number
  estimated_cost_usd: number
  job: { status: 'in_progress' | 'ended'; passages: number; done: number; failed: number; created_at: string } | null
  export: { train: number; val: number; created_at: string; folder: string } | null
  model: { status: string; language: string; genre?: string | null; base_model: string; trained_at?: string; train_examples?: number; loaded?: boolean; version?: string | null; training?: boolean } | null
}
export type ParagraphScore = { index: number; offset: number; length: number; text: string; score: number }

export const styleModelApi = {
  styleModelStatus: (language: BookLanguage, genre: Genre) =>
    request<StyleModelStatus>(`/api/style-model/${language}/${genre}`),
  startNeutralize: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/neutralize`, { method: 'POST' }),
  pollNeutralize: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/job`),
  exportStyleData: (language: BookLanguage, genre: Genre) =>
    request<unknown>(`/api/style-model/${language}/${genre}/export`, { method: 'POST' }),
  styleScore: (slug: string, n: number) =>
    request<ParagraphScore[]>(`${p(slug)}/chapters/${n}/style-score`, { method: 'POST' }),
  styleRewrite: (slug: string, text: string) =>
    request<{ original: string; text: string }>(`${p(slug)}/style-rewrite`, json('POST', { text })),
}

export const isNeutralizeRunning = (status: StyleModelStatus) => status.job?.status === 'in_progress'
