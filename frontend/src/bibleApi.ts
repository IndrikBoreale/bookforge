import { request, json, p, type Model, post, del } from './api'
import { type AdoptResult } from './timelineApi'

// Story Bible.
// Types come from the generated OpenAPI schema (see api.ts).

export type Entity = Model<'Entity'>
export type EntityType = Entity['type']
export const ENTITY_TYPES = [
  'character',
  'place',
  'organization',
  'item',
  'term',
] as const satisfies readonly EntityType[]
/** The voice profile is edited on its own (`VoiceProfile`), so the entry form leaves it out. */
export type EntityInput = Omit<Entity, 'id' | 'created_at' | 'updated_at' | 'voice'> & Partial<Pick<Entity, 'voice'>>

export const bibleApi = {
  listEntities: (slug: string) => request<Entity[]>(`${p(slug)}/bible`),
  createEntity: (slug: string, data: EntityInput) =>
    request<Entity>(`${p(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<EntityInput>) =>
    request<Entity>(`${p(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    del(`${p(slug)}/bible/${id}`),
  bibleFromScript: (slug: string) =>
    post<AdoptResult>(`${p(slug)}/bible/from-script`),
}
