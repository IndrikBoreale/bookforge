import { request, json, p, type Body, type Model } from './api'

// Simulated beta readers (M21): reader personas. Types come from the generated OpenAPI schema.

export type Persona = Model<'Persona'>
export type PersonaCreate = Body<'PersonaCreate'>
export type PersonaUpdate = Body<'PersonaUpdate'>
export type Patience = Persona['patience']
export type Focus = Persona['focus'][number]

export const PATIENCE_VALUES = ['low', 'medium', 'high'] as const satisfies readonly Patience[]
export const FOCUS_VALUES = [
  'plot',
  'characters',
  'worldbuilding',
  'romance',
  'action',
] as const satisfies readonly Focus[]
export const MAX_PERSONAS = 5

const base = (slug: string) => `${p(slug)}/beta-readers`

export const betaReadersApi = {
  listPersonas: (slug: string) => request<Persona[]>(`${base(slug)}/personas`),
  createPersona: (slug: string, data: PersonaCreate) =>
    request<Persona>(`${base(slug)}/personas`, json('POST', data)),
  updatePersona: (slug: string, id: number, data: PersonaUpdate) =>
    request<Persona>(`${base(slug)}/personas/${id}`, json('PUT', data)),
  deletePersona: (slug: string, id: number) =>
    request<void>(`${base(slug)}/personas/${id}`, { method: 'DELETE' }),
  suggestPersonas: (slug: string, count: number, replace: boolean) =>
    request<Persona[]>(`${base(slug)}/personas/suggest`, json('POST', { count, replace })),
}
