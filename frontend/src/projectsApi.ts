import { del, request, json, p, upload, type BookLanguage, type Genre, type Model, type Project } from './api'

// Projects, script upload and genre settings.
// Types come from the generated OpenAPI schema (see api.ts).

export type GenreSettings = Model<'GenreSettings'>
export type Anglicisms = GenreSettings['anglicisms']
export type Spice = GenreSettings['spice']
export type GenreInfo = Model<'GenreInfo'>
export type Subgenre = GenreInfo['subgenres'][number]
export type BookInfo = Model<'BookInfo'>
export type ScriptFile = Model<'ScriptFile'>

export const projectsApi = {
  getGenre: (genre: Genre, language: BookLanguage) =>
    request<GenreInfo>(`/api/genres/${genre}?language=${language}`),
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (data: {
    title: string
    language: BookLanguage
    genre: Genre
    extra_genres?: Genre[]
    description?: string
    template_id?: string
  }) =>
    request<Project>('/api/projects', json('POST', data)),
  getProject: (slug: string) => request<Project>(p(slug)),
  updateProject: (slug: string, data: Partial<Project>) =>
    request<Project>(p(slug), json('PATCH', data)),
  listScript: (slug: string) => request<ScriptFile[]>(`${p(slug)}/script`),
  uploadScript: (slug: string, files: File[]) => upload<ScriptFile[]>(`${p(slug)}/script`, { files }),
  readScript: (slug: string, name: string) =>
    request<{ name: string; content: string }>(`${p(slug)}/script/${encodeURIComponent(name)}`),
  deleteScript: (slug: string, name: string) =>
    del(`${p(slug)}/script/${encodeURIComponent(name)}`),
}
