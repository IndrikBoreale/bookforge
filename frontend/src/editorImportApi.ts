import { request, json, p, upload, type Model } from './api'

// Editor round trip: Word file with tracked changes and comments back into the chapters.
// Types come from the generated OpenAPI schema (see api.ts).

export type EditorImport = Model<'EditorImport'>
export type ChapterImport = Model<'ChapterImport'>
export type EditorChange = Model<'EditorChange'>

export const editorImportApi = {
  get: (slug: string) => request<EditorImport | null>(`${p(slug)}/editor-import`),
  /** Local, no Claude call: reads the Word file and places the changes */
  importFile: (slug: string, file: File) => upload<EditorImport>(`${p(slug)}/editor-import`, { file }),
  apply: (slug: string, chapter: number, accept: number[]) =>
    request<EditorImport>(`${p(slug)}/editor-import/chapters/${chapter}`, json('POST', { accept })),
}
