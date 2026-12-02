import { request, json, p, type Model } from './api'

// Per-chapter checks (M4).
// Types come from the generated OpenAPI schema (see api.ts).

export type Issue = Model<'app__checks__models__Issue'>
export type IssueKind = Issue['kind']
export type CheckReport = Model<'CheckReport'>

export const checksApi = {
  checkChapter: (slug: string, n: number) =>
    request<CheckReport>(`${p(slug)}/chapters/${n}/check`, { method: 'POST' }),
  addDictionaryWord: (slug: string, word: string) =>
    request<string[]>(`${p(slug)}/dictionary`, json('POST', { word })),
  ignoreIssue: (slug: string, rule_id: string, text: string) =>
    request<void>(`${p(slug)}/ignored-issues`, json('POST', { rule_id, text })),
}
