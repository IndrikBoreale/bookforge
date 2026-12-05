import type { Project } from './api'

/** A project's name in lists: a translation keeps its source's title, so it gets its language. */
export function projectLabel(p: Pick<Project, 'title' | 'language' | 'translation_of'>): string {
  return p.translation_of ? `${p.title} (${p.language.toUpperCase()})` : p.title
}
