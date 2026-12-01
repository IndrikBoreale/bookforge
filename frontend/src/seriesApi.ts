import {
  json,
  request,
  type BookLanguage,
  type EntityType,
  type Genre,
  type Project,
  type SharedField,
} from './api'

export type Series = {
  slug: string
  title: string
  description: string
  language: BookLanguage
  genre: Genre
  extra_genres: Genre[]
  naming_rules: string[]
  volumes: string[]
  created_at: string
  updated_at: string
}

export type VolumeInfo = {
  number: number
  slug: string
  title: string
  chapters: number
  approved: number
  overrides: SharedField[]
  summary: string
  summary_generated: boolean
  summary_outdated: boolean
}

export type SeriesDetail = Series & { volume_info: VolumeInfo[] }

export type EntityOverride = {
  volume: string
  description: string
  attributes: Record<string, string>
  updated_at: string
}

export type SeriesEntity = {
  id: number
  type: EntityType
  name: string
  aliases: string[]
  description: string
  attributes: Record<string, string>
  first_chapter: number | null
  first_volume: number
  origin: string | null
  overrides: EntityOverride[]
  created_at: string
  updated_at: string
}

export type VolumeEntity = SeriesEntity & { base_description: string; override_from: string | null }

export type SeriesEntityInput = {
  type: EntityType
  name: string
  aliases: string[]
  description: string
  first_volume: number
}

const s = (slug: string) => `/api/series/${encodeURIComponent(slug)}`
const v = (slug: string, project: string) => `${s(slug)}/volumes/${encodeURIComponent(project)}`

export const seriesApi = {
  list: () => request<Series[]>('/api/series'),
  create: (data: {
    title: string
    from_project?: string
    language?: BookLanguage
    genre?: Genre
  }) => request<SeriesDetail>('/api/series', json('POST', data)),
  get: (slug: string) => request<SeriesDetail>(s(slug)),
  update: (slug: string, data: Partial<{ title: string; description: string; volumes: string[] }>) =>
    request<SeriesDetail>(s(slug), json('PATCH', data)),
  remove: (slug: string) => request<void>(s(slug), { method: 'DELETE' }),

  addVolume: (slug: string, project: string) =>
    request<SeriesDetail>(`${s(slug)}/volumes`, json('POST', { project })),
  nextVolume: (slug: string, title: string) =>
    request<Project>(`${s(slug)}/volumes/next`, json('POST', { title })),
  removeVolume: (slug: string, project: string) =>
    request<void>(v(slug, project), { method: 'DELETE' }),
  adopt: (slug: string, project: string, fields?: SharedField[]) =>
    request<SeriesDetail>(`${v(slug, project)}/adopt`, json('POST', { fields: fields ?? null })),
  reset: (slug: string, project: string, fields?: SharedField[]) =>
    request<Project>(`${v(slug, project)}/reset`, json('POST', { fields: fields ?? null })),
  setSummary: (slug: string, project: string, summary: string) =>
    request<SeriesDetail>(`${v(slug, project)}/summary`, json('PUT', { summary })),
  generateSummary: (slug: string, project: string) =>
    request<SeriesDetail>(`${v(slug, project)}/summary`, { method: 'POST' }),
  volumeBible: (slug: string, project: string) =>
    request<VolumeEntity[]>(`${v(slug, project)}/bible`),
  promoteAll: (slug: string, project: string) =>
    request<{ promoted: string[]; conflicts: string[] }>(`${v(slug, project)}/promote`, {
      method: 'POST',
    }),

  bible: (slug: string) => request<SeriesEntity[]>(`${s(slug)}/bible`),
  createEntity: (slug: string, data: SeriesEntityInput) =>
    request<SeriesEntity>(`${s(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<SeriesEntityInput>) =>
    request<SeriesEntity>(`${s(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    request<void>(`${s(slug)}/bible/${id}`, { method: 'DELETE' }),
  setOverride: (slug: string, id: number, project: string, description: string) =>
    request<SeriesEntity>(
      `${s(slug)}/bible/${id}/overrides/${encodeURIComponent(project)}`,
      json('PUT', { description }),
    ),
  deleteOverride: (slug: string, id: number, project: string) =>
    request<SeriesEntity>(`${s(slug)}/bible/${id}/overrides/${encodeURIComponent(project)}`, {
      method: 'DELETE',
    }),
}
