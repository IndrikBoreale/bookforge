import type { Genre } from './api'
import type { GenreRecipe, GenreSettings } from './projectsApi'

/** The genre settings a recipe sets: subgenres of main and mixed-in genres, optional spice. */
export function recipeSettings(r: GenreRecipe): Partial<GenreSettings> {
  const subs = Object.entries(r.extras).filter((e): e is [string, string] => !!e[1])
  return {
    subgenre: r.subgenre,
    extra_subgenres: Object.fromEntries(subs),
    ...(r.settings.spice ? { spice: r.settings.spice } : {}),
  }
}

/** The genres a recipe mixes into its main genre. */
export const recipeExtras = (r: GenreRecipe) => Object.keys(r.extras) as Genre[]
