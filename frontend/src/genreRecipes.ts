import type { Genre } from './api'
import type { GenreRecipe, GenreSettings } from './projectsApi'

/** The genres a recipe mixes into its main genre. */
export const recipeExtras = (r: GenreRecipe) => Object.keys(r.extras) as Genre[]

/** The genre settings a recipe sets: subgenres of main and mixed-in genres, optional spice,
 * switched-off guidelines and custom rules. `extras`: the mixed-in genres, if changed since. */
export function recipeSettings(r: GenreRecipe, extras = recipeExtras(r)): Partial<GenreSettings> {
  const subs = Object.entries(r.extras).filter((e): e is [string, string] => !!e[1])
  return {
    subgenre: r.subgenre,
    extra_subgenres: Object.fromEntries(subs),
    ...(r.settings.spice ? { spice: r.settings.spice } : {}),
    disabled: r.settings.disabled.filter((key) => !key.includes(':') || extras.includes(key.split(':')[0] as Genre)),
    custom: r.settings.custom,
  }
}

export interface RuleChoice {
  /** Keys of switched-off guidelines: plain ID for the main genre, "<genre>:<id>" for a mixed-in one. */
  disabled: string[]
  /** Custom rules, one per line. */
  custom: string
  /** What the recipe applied last added to both, so the next recipe can take it back. */
  fromRecipe: { disabled: string[]; custom: string[] }
}

/**
 * Switched-off and custom rules after applying a recipe. The author's own stay: a custom rule always,
 * a switched-off one while its genre is in the mix, also when that genre becomes the main genre or
 * stops being it.
 */
export function applyRules(r: GenreRecipe, main: Genre | '', now: RuleChoice): RuleChoice {
  const genres = [r.genre, ...recipeExtras(r)]
  const ownDisabled = now.disabled
    .filter((key) => !now.fromRecipe.disabled.includes(key))
    .map((key) => (key.includes(':') ? key.split(':') : [main, key]))
    .filter(([genre]) => genres.includes(genre as Genre))
    .map(([genre, id]) => (genre === r.genre ? id : `${genre}:${id}`))
  const ownLines = now.custom.split('\n').filter((line) => !now.fromRecipe.custom.includes(line.trim()))
  const disabled = r.settings.disabled.filter((key) => !ownDisabled.includes(key))
  const custom = r.settings.custom.filter((rule) => !ownLines.some((line) => line.trim() === rule))
  return {
    disabled: [...ownDisabled, ...disabled].sort(),
    custom: [...(ownLines.some((line) => line.trim()) ? ownLines : []), ...custom].join('\n'),
    fromRecipe: { disabled, custom },
  }
}
