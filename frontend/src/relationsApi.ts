import { del, json, p, post, request, type Body, type Model } from './api'

// Relationships between characters and the places of the book.
// Types come from the generated OpenAPI schema (see api.ts).

export type Relation = Model<'Relation'>
export type RelationKind = Relation['kind']
export type RelationInput = Body<'RelationInput'>
export type RelationOverview = Model<'RelationOverview'>
export type Place = Model<'Place'>

export const RELATION_KINDS = [
  'family',
  'love',
  'friendship',
  'alliance',
  'work',
  'rivalry',
  'enmity',
  'other',
  'ended',
] as const satisfies readonly RelationKind[]

const base = (slug: string) => `${p(slug)}/relations`

export const relationsApi = {
  overview: (slug: string) => request<RelationOverview>(base(slug)),
  create: (slug: string, data: RelationInput) => request<Relation>(base(slug), json('POST', data)),
  update: (slug: string, id: number, data: Partial<RelationInput>) =>
    request<Relation>(`${base(slug)}/${id}`, json('PATCH', data)),
  remove: (slug: string, id: number) => del(`${base(slug)}/${id}`),
  /** One Claude call over the chapter summaries; replaces the open proposals */
  suggest: (slug: string) => post<RelationOverview>(`${base(slug)}/suggest`),
}
