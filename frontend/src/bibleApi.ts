import { request, json, p, type Model } from './api'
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
export type EntityStatus = Entity['status']
export type EntityInput = Omit<Entity, 'id' | 'created_at' | 'updated_at'>

export const bibleApi = {
  listEntities: (slug: string) => request<Entity[]>(`${p(slug)}/bible`),
  createEntity: (slug: string, data: EntityInput) =>
    request<Entity>(`${p(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<EntityInput>) =>
    request<Entity>(`${p(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    request<void>(`${p(slug)}/bible/${id}`, { method: 'DELETE' }),
  bibleFromScript: (slug: string) =>
    request<AdoptResult>(`${p(slug)}/bible/from-script`, { method: 'POST' }),
}
