import { request, json, p, type Body, type Model } from './api'

// Clarifying questions before a chapter draft (M26).
// Types come from the generated OpenAPI schema (see api.ts).

export type Question = Model<'Question'>
export type AnswerRequest = Body<'AnswerRequest'>
export type AnswerTarget = NonNullable<AnswerRequest['target']>

const base = (slug: string, n: number) => `${p(slug)}/chapters/${n}/questions`

export const clarifyApi = {
  list: (slug: string, n: number) => request<Question[]>(base(slug, n)),
  /** Claude asks new questions; they replace the unanswered ones. */
  ask: (slug: string, n: number) => request<Question[]>(base(slug, n), { method: 'POST' }),
  answer: (slug: string, n: number, id: number, data: AnswerRequest) =>
    request<Question>(`${base(slug, n)}/${id}`, json('PATCH', data)),
  remove: (slug: string, n: number, id: number) =>
    request<void>(`${base(slug, n)}/${id}`, { method: 'DELETE' }),
}
