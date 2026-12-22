import { download, json, p, post, request, type Body, type Model } from './api'

// Audiobook preparation: pronunciation lexicon and recording script.
// Types come from the generated OpenAPI schema (see api.ts).

export type Audiobook = Model<'Audiobook'>
export type Pronunciation = Model<'Pronunciation'>
export type ScriptFormat = 'ssml' | 'text'

const base = (slug: string) => `${p(slug)}/audiobook`

export const audiobookApi = {
  get: (slug: string) => request<Audiobook>(base(slug)),
  save: (slug: string, data: Body<'StoredAudiobook'>) => request<Audiobook>(base(slug), json('PUT', data)),
  /** At most one Claude call; the entries are not saved */
  suggest: (slug: string) => post<Pronunciation[]>(`${base(slug)}/suggest`),
  exportScript: (slug: string, format: ScriptFormat) => download(`${base(slug)}/export/${format}`, 'audiobook.zip'),
}
