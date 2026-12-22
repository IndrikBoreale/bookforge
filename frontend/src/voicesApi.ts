import { json, p, post, request, type Model } from './api'

// Voice profiles of characters: suggestion and dialogue check, one Claude call each.
// Types come from the generated OpenAPI schema (see api.ts).

export type Voice = Model<'Voice'>
export type VoiceCheckResult = Model<'VoiceCheckResult'>

export const voicesApi = {
  /** `entityId` is negative for an entry of the series Bible. The profile is not saved. */
  suggest: (slug: string, entityId: number) =>
    request<Voice>(`${p(slug)}/voices/suggest`, json('POST', { entity_id: entityId })),
  check: (slug: string, chapter: number) =>
    post<VoiceCheckResult>(`${p(slug)}/chapters/${chapter}/voices/check`),
}

export const hasVoice = (v: Voice) =>
  !!(v.style || v.address || v.habits.length || v.avoid.length || v.examples.length)
