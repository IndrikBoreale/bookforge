import { request, json, p, type Model } from './api'
import type { LogicIssue } from './chaptersApi'
import type { StateConflict } from './timelineApi'

// Located fix proposals for logic issues of the whole-book review (M20).
// Types come from the generated OpenAPI schema (see api.ts).

export type IssueFix = Model<'IssueFix'>
export type FixEdit = Model<'FixEdit'>
export type EditPreview = Model<'EditPreview'>
export type FixQueue = Model<'FixQueue'>
export type FixJob = Model<'FixJob'>
export type ProposeAllResult = Model<'ProposeAllResult'>

export const autofixApi = {
  get: (slug: string, issueId: number) => request<IssueFix | null>(`${p(slug)}/autofix/issues/${issueId}`),
  propose: (slug: string, issueId: number, instruction = '') =>
    request<IssueFix>(`${p(slug)}/autofix/issues/${issueId}/propose`, json('POST', { instruction })),
  accept: (slug: string, fixId: number, replacements: Record<string, string> = {}) =>
    request<IssueFix>(`${p(slug)}/autofix/fixes/${fixId}/accept`, json('POST', { replacements })),
  reject: (slug: string, fixId: number) =>
    request<IssueFix>(`${p(slug)}/autofix/fixes/${fixId}/reject`, { method: 'POST' }),
  // Runs the verification of an accepted fix again (it failed or was skipped on accept)
  verify: (slug: string, fixId: number) =>
    request<IssueFix>(`${p(slug)}/autofix/fixes/${fixId}/verify`, { method: 'POST' }),
  // Book tab queue and "Propose all" (immediate, or as a batch that `job` polls)
  queue: (slug: string) => request<FixQueue>(`${p(slug)}/autofix/queue`),
  proposeAll: (slug: string) => request<ProposeAllResult>(`${p(slug)}/autofix/propose-all`, { method: 'POST' }),
  job: (slug: string) => request<FixJob | null>(`${p(slug)}/autofix/job`),
  // A conflict of the state check (M12) as an open issue of the chapter (reused if it is one)
  fromConflict: (slug: string, n: number, conflict: StateConflict) =>
    request<LogicIssue>(`${p(slug)}/autofix/state-conflicts/${n}`, json('POST', conflict)),
}

export const isFixJobRunning = (job?: FixJob | null) => job?.status === 'in_progress'
