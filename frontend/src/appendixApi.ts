import { request, json, p, post, type Body, type Model } from './api'

// Appendices of the exported book: characters, places, glossary and "Previously".
// Types come from the generated OpenAPI schema (see api.ts).

export type Appendix = Model<'Appendix'>
export type AppendixEntry = Model<'AppendixEntry'>
export type AppendixSettings = Model<'AppendixSettings'>
export type AppendixSection = AppendixEntry['section']
export type AppendixUpdate = Body<'AppendixUpdate'>
export const APPENDIX_SECTIONS = [
  'characters',
  'places',
  'glossary',
] as const satisfies readonly AppendixSection[]

export const appendixApi = {
  get: (slug: string) => request<Appendix>(`${p(slug)}/appendix`),
  update: (slug: string, data: AppendixUpdate) =>
    request<Appendix>(`${p(slug)}/appendix`, json('PUT', data)),
  generate: (slug: string) => post<Appendix>(`${p(slug)}/appendix/generate`),
}
