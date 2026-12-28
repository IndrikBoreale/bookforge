import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { type BookLanguage, type Genre, type Project } from './api'
import { applyRules, recipeExtras, recipeSettings } from './genreRecipes'
import { projectsApi, type GenreInfo, type GenreItem, type GenreRecipe, type Subgenre } from './projectsApi'
import { useApiData } from './useApi'
import { same, useEdits } from './useEdits'

/** The entries of a text field, one per line (or as `separator` says), without empty ones. */
export const toList = (text: string, separator: string | RegExp = '\n') =>
  text
    .split(separator)
    .map((entry) => entry.trim())
    .filter(Boolean)

const toFields = ({ genre, extra_genres, genre_settings: gs }: Project) => ({
  genre: genre ?? ('' as const),
  subgenre: gs.subgenre ?? '',
  anglicisms: gs.anglicisms,
  infoDump: gs.info_dump_words,
  spice: gs.spice,
  // Always sorted, so a guideline switched off and on again is no change
  disabled: [...gs.disabled].sort(),
  custom: gs.custom.join('\n'),
  extraGenres: extra_genres ?? [],
  extraSubgenres: (gs.extra_subgenres ?? {}) as Record<string, string>,
  // Not saved: from then on these are the author's
  fromRecipe: { disabled: [] as string[], custom: [] as string[] },
})
type Fields = ReturnType<typeof toFields>

const mixedIn = ({ genre, extraGenres }: Fields) => extraGenres.filter((g) => g !== genre)

/** The genre part of the project update, or nothing while no genre is chosen. */
function toPayload(values: Fields) {
  const { genre, subgenre, extraSubgenres, anglicisms, infoDump, spice, disabled, custom } = values
  if (!genre) return {}
  const extras = mixedIn(values)
  return {
    genre,
    extra_genres: extras,
    genre_settings: {
      subgenre: subgenre || null,
      extra_subgenres: Object.fromEntries(extras.filter((g) => extraSubgenres[g]).map((g) => [g, extraSubgenres[g]])),
      anglicisms,
      info_dump_words: infoDump,
      spice,
      disabled,
      custom: toList(custom),
    },
  }
}

/** Without a mixed-in genre, its subgenre and its deselected guidelines. */
const withoutExtra = ({ extraGenres, extraSubgenres, disabled }: Fields, g: Genre) => ({
  extraGenres: extraGenres.filter((x) => x !== g),
  extraSubgenres: Object.fromEntries(Object.entries(extraSubgenres).filter(([k]) => k !== g)),
  disabled: disabled.filter((x) => !x.startsWith(`${g}:`)),
})

/** State of the genre part of the settings form (main genre, mix, guidelines). */
export function useGenreSettings(project: Project, language: BookLanguage) {
  const { t } = useTranslation()
  // Kept while the project stays the same: the loads below depend on the list of genres
  const saved = useMemo(() => toFields(project), [project])
  // Without a genre nothing is sent, but a change is still input
  const form = useEdits(saved, (v) => (v.genre ? toPayload(v) : v))
  const { values, edit } = form
  const { genre, subgenre, infoDump, spice, disabled, extraGenres, extraSubgenres, fromRecipe } = values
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
    // The main genre cannot also be mixed in
    const patch: Partial<Fields> = extraGenres.includes(next) ? withoutExtra(values, next) : {}
    if (next !== project.genre) {
      // Subgenre and deselected guidelines belong to the previous main genre
      patch.subgenre = ''
      patch.disabled = disabled.filter((x) => x.includes(':') && !x.startsWith(`${next}:`))
    }
    edit({ ...patch, genre: next })
  }

  function toggleExtra(g: Genre, on: boolean) {
    edit(on ? { extraGenres: [...extraGenres.filter((x) => x !== g), g] } : withoutExtra(values, g))
  }

  /** Main genre, subgenres, mixed-in genres and settings of a combination recipe. */
  function applyRecipe(r: GenreRecipe) {
    const extras = recipeExtras(r)
    const settings = recipeSettings(r)
    edit({
      genre: r.genre,
      subgenre: r.subgenre ?? '',
      extraGenres: extras,
      extraSubgenres: settings.extra_subgenres ?? {},
      ...applyRules(r, genre, values),
      ...(settings.spice && { spice: settings.spice }),
    })
  }

  function toggleGuideline(id: string, on: boolean) {
    edit({
      disabled: on ? disabled.filter((x) => x !== id) : [...disabled, id].sort(),
      // Now the author's own choice, which the next recipe keeps
      fromRecipe: { ...fromRecipe, disabled: fromRecipe.disabled.filter((x) => x !== id) },
    })
  }

  const fill = (text: string) =>
    text.replaceAll('{info_dump_words}', String(infoDump)).replaceAll('{spice}', t(`settings.spiceLevel.${spice}`))

  // Main genre first, then the mixed-in genres. IDs already shown for an earlier genre are
  // skipped, as in the backend. Deselected guidelines of mixed-in genres are "<genre>:<id>".
  const activeExtras = mixedIn(values)
  const genreInfos: GenreInfo[] = info
    ? [info, ...activeExtras.flatMap((g) => (extraInfos[g] ? [extraInfos[g]] : []))]
    : []
  const keyOf = (g: Genre, id: string) => (g === genre ? id : `${g}:${id}`)
  /** The selected subgenre of one of the project's genres, if any. */
  const subOf = (i: GenreInfo) => i.subgenres.find((s) => s.id === (i.genre === genre ? subgenre : extraSubgenres[i.genre]))
  // A subgenre's own items follow the genre's items as "<subgenre>.<id>" or replace the genre's item
  // with the same ID, as in the backend. With `rules`, criteria that check another rule are left out.
  function merged(pick: (i: GenreInfo | Subgenre) => GenreItem[], rules?: Set<string>) {
    const seen = new Set<string>()
    return genreInfos.flatMap((i) => {
      const sub = subOf(i)
      const subItems = sub ? pick(sub) : []
      const own = pick(i).map((item) => {
        const replacing = subItems.find((x) => x.replaces && x.id === item.id)
        return { ...(replacing ?? item), sub: undefined as Subgenre | undefined, replacedBy: replacing && sub }
      })
      const extra = subItems
        .filter((item) => !item.replaces)
        .map((item) => ({
          ...item, id: `${sub!.id}.${item.id}`, rule: item.rule && `${sub!.id}.${item.rule}`, sub, replacedBy: undefined,
        }))
      return [...own, ...extra]
        .filter((item) => {
          if (seen.has(item.id) || (rules && item.rule && !rules.has(item.rule))) return false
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
  const activeRules = guidelines.filter((g) => !disabled.includes(g.key)).map((g) => g.id)
  const criteria = merged((i) => i.review_criteria, new Set(activeRules))
  // The spice level only matters where a guideline uses it (romance, romantasy)
  const usesSpice = [...guidelines, ...criteria].some((g) => g.text.includes('{spice}'))

  /** The guidelines or the author's own rules are changed and not saved. */
  const rulesChanged = form.dirty && !(same(disabled, saved.disabled) && same(toList(values.custom), toList(saved.custom)))

  const error = infoData.error ?? extraData.error
  return {
    ...values, form, edit, usesSpice, info, extraInfos, activeExtras, guidelines, criteria, texts, changeGenre,
    toggleExtra, toggleGuideline, rulesChanged, fill, applyRecipe, subOf, language, payload: () => toPayload(values), error,
  }
}

export type GenreSettings = ReturnType<typeof useGenreSettings>
