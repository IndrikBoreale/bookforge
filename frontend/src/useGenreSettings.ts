import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type BookLanguage, type Genre, type Project } from './api'
import { recipeExtras, recipeSettings } from './genreRecipes'
import { projectsApi, type Anglicisms, type GenreInfo, type GenreRecipe, type Spice, type Subgenre } from './projectsApi'
import { useApiData } from './useApi'

/** State of the genre part of the settings form (main genre, mix, guidelines). */
export function useGenreSettings(project: Project, language: BookLanguage) {
  const { t } = useTranslation()
  const gs = project.genre_settings
  const [genre, setGenre] = useState<Genre | ''>(project.genre ?? '')
  const [subgenre, setSubgenre] = useState(gs.subgenre ?? '')
  const [anglicisms, setAnglicisms] = useState<Anglicisms>(gs.anglicisms)
  const [infoDump, setInfoDump] = useState(gs.info_dump_words)
  const [spice, setSpice] = useState<Spice>(gs.spice)
  const [disabled, setDisabled] = useState<string[]>(gs.disabled)
  const [custom, setCustom] = useState(gs.custom.join('\n'))
  const [extraGenres, setExtraGenres] = useState<Genre[]>(project.extra_genres ?? [])
  const [extraSubgenres, setExtraSubgenres] = useState<Record<string, string>>(gs.extra_subgenres ?? {})
  const infoData = useApiData(
    () => (genre ? projectsApi.getGenre(genre, language) : Promise.resolve(null)),
    [genre, language],
  )
  const info = infoData.data
  const extraData = useApiData(
    () =>
      Promise.all(extraGenres.map((g) => projectsApi.getGenre(g, language))).then(
        (infos): Partial<Record<Genre, GenreInfo>> => Object.fromEntries(infos.map((i) => [i.genre, i])),
      ),
    [extraGenres, language],
  )
  const extraInfos = extraData.data ?? {}

  function changeGenre(next: Genre) {
    setGenre(next)
    // The main genre cannot also be mixed in
    if (extraGenres.includes(next)) toggleExtra(next, false)
    if (next !== project.genre) {
      // Subgenre and deselected guidelines belong to the previous main genre
      setSubgenre('')
      setDisabled((d) => d.filter((x) => x.includes(':') && !x.startsWith(`${next}:`)))
    }
  }

  function toggleExtra(g: Genre, on: boolean) {
    setExtraGenres((xs) => (on ? [...xs.filter((x) => x !== g), g] : xs.filter((x) => x !== g)))
    if (!on) {
      // Subgenre and deselected guidelines of a removed genre are dropped
      setExtraSubgenres((subs) => Object.fromEntries(Object.entries(subs).filter(([k]) => k !== g)))
      setDisabled((d) => d.filter((x) => !x.startsWith(`${g}:`)))
    }
  }

  /** Main genre, subgenres, mixed-in genres and settings of a combination recipe. */
  function applyRecipe(r: GenreRecipe) {
    const extras = recipeExtras(r)
    const settings = recipeSettings(r)
    // Deselections stay only where their genre is still in the mix
    setDisabled((d) => d.filter((x) => (x.includes(':') ? extras.includes(x.split(':')[0] as Genre) : r.genre === genre)))
    setGenre(r.genre)
    setSubgenre(r.subgenre ?? '')
    setExtraGenres(extras)
    setExtraSubgenres(settings.extra_subgenres ?? {})
    if (settings.spice) setSpice(settings.spice)
  }

  function toggleGuideline(id: string, on: boolean) {
    setDisabled((d) => (on ? d.filter((x) => x !== id) : [...d, id]))
  }

  const fill = (text: string) =>
    text.replaceAll('{info_dump_words}', String(infoDump)).replaceAll('{spice}', t(`settings.spiceLevel.${spice}`))

  // Main genre first, then the mixed-in genres. IDs already shown for an earlier genre are
  // skipped, as in the backend. Deselected guidelines of mixed-in genres are "<genre>:<id>".
  const activeExtras = extraGenres.filter((g) => g !== genre)
  const genreInfos: GenreInfo[] = info
    ? [info, ...activeExtras.flatMap((g) => (extraInfos[g] ? [extraInfos[g]] : []))]
    : []
  const keyOf = (g: Genre, id: string) => (g === genre ? id : `${g}:${id}`)
  /** The selected subgenre of one of the project's genres, if any. */
  const subOf = (i: GenreInfo) => i.subgenres.find((s) => s.id === (i.genre === genre ? subgenre : extraSubgenres[i.genre]))
  // A subgenre's own items follow the genre's items as "<subgenre>.<id>", as in the backend.
  function merged(pick: (i: GenreInfo | Subgenre) => { id: string; text: string }[]) {
    const seen = new Set<string>()
    return genreInfos.flatMap((i) => {
      const sub = subOf(i)
      const own = pick(i).map((item) => ({ ...item, sub: undefined as Subgenre | undefined }))
      const extra = sub ? pick(sub).map((item) => ({ ...item, id: `${sub.id}.${item.id}`, sub })) : []
      return [...own, ...extra]
        .filter((item) => {
          if (seen.has(item.id)) return false
          seen.add(item.id)
          return true
        })
        .map((item) => ({ ...item, genre: i.genre, key: keyOf(i.genre, item.id) }))
    })
  }
  /** Bible hints or language notes of all genres and their selected subgenres. */
  function texts(pick: (i: GenreInfo | Subgenre) => string[]) {
    return [...new Set(genreInfos.flatMap((i) => [i, ...(subOf(i) ? [subOf(i)!] : [])]).flatMap(pick))]
  }
  const guidelines = merged((i) => i.guidelines)
  const criteria = merged((i) => i.review_criteria)
  // The spice level only matters where a guideline uses it (romance, romantasy)
  const usesSpice = [...guidelines, ...criteria].some((g) => g.text.includes('{spice}'))

  /** The genre part of the project update, or nothing while no genre is chosen. */
  function payload() {
    return genre
      ? {
          genre,
          extra_genres: activeExtras,
          genre_settings: {
            subgenre: subgenre || null,
            extra_subgenres: Object.fromEntries(
              Object.entries(extraSubgenres).filter(([g, sub]) => sub && activeExtras.includes(g as Genre)),
            ),
            anglicisms,
            info_dump_words: infoDump,
            spice,
            disabled,
            custom: custom
              .split('\n')
              .map((r) => r.trim())
              .filter(Boolean),
          },
        }
      : {}
  }

  const error = infoData.error ?? extraData.error
  return {
    genre, subgenre, setSubgenre, anglicisms, setAnglicisms, infoDump, setInfoDump, spice, setSpice,
    usesSpice, disabled, custom, setCustom, extraSubgenres, setExtraSubgenres, info, extraInfos,
    activeExtras, guidelines, criteria, texts, changeGenre, toggleExtra, toggleGuideline, fill,
    applyRecipe, subOf, language, payload, error,
  }
}

export type GenreSettings = ReturnType<typeof useGenreSettings>
