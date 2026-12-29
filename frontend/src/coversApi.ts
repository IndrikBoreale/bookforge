import { p, request, upload, type Model, type Project } from './api'

// Cover of a book (M33): upload, removal and the addresses of the picture.

export type CoverInfo = Model<'CoverInfo'>

export const coversApi = {
  upload: (slug: string, file: File) => upload<Project>(`${p(slug)}/cover`, { file }),
  remove: (slug: string) => request<Project>(`${p(slug)}/cover`, { method: 'DELETE' }),
  info: (slug: string) => request<CoverInfo | null>(`${p(slug)}/cover/info`),
}

/** What a cover or its placeholder needs of a book. */
export type Covered = Pick<Project, 'slug' | 'title' | 'language' | 'cover'>

/** Address of the picture; `project.cover` changes with it, so the browser may keep each one. */
export function coverUrl(project: Covered, size: 'small' | 'full' = 'small') {
  return `${p(project.slug)}/cover?size=${size}&v=${encodeURIComponent(project.cover ?? '')}`
}
