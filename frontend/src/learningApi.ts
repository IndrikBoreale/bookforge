import { request, json, type BookLanguage, type Genre, type Model } from './api'

// Learned rules (M7).
// Types come from the generated OpenAPI schema (see api.ts).

export type LearnedRule = Model<'LearnedRule'>
export type RuleStatus = LearnedRule['status']
export type LearningRun = Model<'LearningRun'>

export const learningApi = {
  listRules: (language?: BookLanguage) =>
    request<LearnedRule[]>(`/api/learning/rules${language ? `?language=${language}` : ''}`),
  createRule: (data: { language: BookLanguage; text: string; genre?: Genre | null }) =>
    request<LearnedRule>('/api/learning/rules', json('POST', data)),
  updateRule: (id: number, data: { text?: string; status?: RuleStatus; genre?: Genre | 'general' }) =>
    request<LearnedRule>(`/api/learning/rules/${id}`, json('PATCH', data)),
  deleteRule: (id: number) => request<void>(`/api/learning/rules/${id}`, { method: 'DELETE' }),
  learningRuns: () => request<LearningRun[]>('/api/learning/runs'),
}
