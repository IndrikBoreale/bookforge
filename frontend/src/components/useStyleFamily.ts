import type { BookLanguage, Genre, StyleFamily } from '../api'
import { projectsApi } from '../projectsApi'
import { useApiData } from '../useApi'

/**
 * Style model family of a project genre (`style_family` of the genre data), `null` without a
 * genre, `undefined` while loading. Related genres share one family, e.g. crime and thriller.
 */
export function useStyleFamily(language: BookLanguage, genre: Genre | null | undefined): StyleFamily | null | undefined {
  const { data } = useApiData(() => (genre ? projectsApi.listGenres(language) : Promise.resolve(null)), [language, genre])
  if (!genre) return null
  if (!data) return undefined
  return data.find((g) => g.id === genre)?.style_family ?? null
}
