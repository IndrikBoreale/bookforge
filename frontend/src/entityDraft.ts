import type { EntityType } from './bibleApi'

/** Form state shared by the book Bible and the series Bible: aliases are edited as one text. */
export type EntityDraft = {
  type: EntityType
  name: string
  aliasText: string
  description: string
}

export const aliasesToText = (aliases: string[]) => aliases.join(', ')

export const textToAliases = (text: string) =>
  text
    .split(',')
    .map((a) => a.trim())
    .filter(Boolean)
