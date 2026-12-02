import { request, json, p, type BookLanguage, type Genre, type Model, type Project } from './api'

// Projects, script upload and genre settings.
// Types come from the generated OpenAPI schema (see api.ts).

export type GenreSettings = Model<'GenreSettings'>
export type Anglicisms = GenreSettings['anglicisms']
export type GenreInfo = Model<'GenreInfo'>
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
  uploadScript: (slug: string, files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return request<ScriptFile[]>(`${p(slug)}/script`, { method: 'POST', body: form })
  },
  readScript: (slug: string, name: string) =>
    request<{ name: string; content: string }>(`${p(slug)}/script/${encodeURIComponent(name)}`),
  deleteScript: (slug: string, name: string) =>
    request<void>(`${p(slug)}/script/${encodeURIComponent(name)}`, { method: 'DELETE' }),
}
