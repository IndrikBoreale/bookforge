import { request, json, p, type Model } from './api'

// Located fix proposals for logic issues of the whole-book review (M20).
// Types come from the generated OpenAPI schema (see api.ts).

export type IssueFix = Model<'IssueFix'>
export type FixStatus = IssueFix['status']
export type FixEdit = Model<'FixEdit'>
export type EditPreview = Model<'EditPreview'>

export const autofixApi = {
  get: (slug: string, issueId: number) => request<IssueFix | null>(`${p(slug)}/autofix/issues/${issueId}`),
  propose: (slug: string, issueId: number, instruction = '') =>
    request<IssueFix>(`${p(slug)}/autofix/issues/${issueId}/propose`, json('POST', { instruction })),
  accept: (slug: string, fixId: number, replacements: Record<string, string> = {}) =>
    request<IssueFix>(`${p(slug)}/autofix/fixes/${fixId}/accept`, json('POST', { replacements })),
  reject: (slug: string, fixId: number) =>
    request<IssueFix>(`${p(slug)}/autofix/fixes/${fixId}/reject`, { method: 'POST' }),
}
