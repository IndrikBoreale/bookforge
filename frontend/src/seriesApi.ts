import { json, request, type BookLanguage, type Body, type Genre, type Model, type Project, type SharedField, post, del } from './api'

// Types come from the generated OpenAPI schema (see api.ts).
export type Series = Model<'Series'>
export type VolumeInfo = Model<'VolumeInfo'>
export type MissingVolume = Model<'MissingVolume'>
export type SeriesDetail = Model<'SeriesDetail'>
export type SeriesCosts = Model<'SeriesCosts'>
export type SeriesUpdated = Model<'SeriesUpdated'>
export type NoLongerSeen = Model<'NoLongerSeen'>
export type EntityOverride = Model<'EntityOverride'>
export type SeriesEntity = Model<'SeriesEntity'>
export type VolumeEntity = Model<'VolumeEntity'>
export type SeriesEntityInput = Body<'SeriesEntityCreate'>
export type PromoteResult = Model<'PromoteResult'>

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
  /** What the series has cost so far, in total and per volume. */
  costs: (slug: string) => request<SeriesCosts>(`${s(slug)}/costs`),
  update: (slug: string, data: Partial<{ title: string; description: string; volumes: string[] }>) =>
    request<SeriesUpdated>(s(slug), json('PATCH', data)),
  remove: (slug: string) => del(s(slug)),

  addVolume: (slug: string, project: string) =>
    request<SeriesDetail>(`${s(slug)}/volumes`, json('POST', { project })),
  nextVolume: (slug: string, title: string) =>
    request<Project>(`${s(slug)}/volumes/next`, json('POST', { title })),
  removeVolume: (slug: string, project: string) =>
    del(v(slug, project)),
  adopt: (slug: string, project: string, fields?: SharedField[]) =>
    request<SeriesDetail>(`${v(slug, project)}/adopt`, json('POST', { fields: fields ?? null })),
  reset: (slug: string, project: string, fields?: SharedField[]) =>
    request<Project>(`${v(slug, project)}/reset`, json('POST', { fields: fields ?? null })),
  setSummary: (slug: string, project: string, summary: string) =>
    request<SeriesDetail>(`${v(slug, project)}/summary`, json('PUT', { summary })),
  generateSummary: (slug: string, project: string) =>
    post<SeriesDetail>(`${v(slug, project)}/summary`),
  volumeBible: (slug: string, project: string) =>
    request<VolumeEntity[]>(`${v(slug, project)}/bible`),
  promoteAll: (slug: string, project: string) =>
    post<PromoteResult>(`${v(slug, project)}/promote`),

  bible: (slug: string) => request<SeriesEntity[]>(`${s(slug)}/bible`),
  createEntity: (slug: string, data: SeriesEntityInput) =>
    request<SeriesEntity>(`${s(slug)}/bible`, json('POST', data)),
  updateEntity: (slug: string, id: number, data: Partial<SeriesEntityInput>) =>
    request<SeriesEntity>(`${s(slug)}/bible/${id}`, json('PATCH', data)),
  deleteEntity: (slug: string, id: number) =>
    del(`${s(slug)}/bible/${id}`),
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
