import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import type { ChapterCtx } from './chapterContext'
import type { PaletteCommand } from '../paletteCommand'

/**
 * A tab of the chapter's tool rail (`ChapterToolRail`). `id` is its `?panel=` value, `titleKey`
 * its label and panel heading, `tipKey` the info icon next to the heading, `badge` a count on
 * the tab. A new chapter tool adds a file `components/chapterPanels/<id>.tsx` that exports
 * `panel`; `ChapterPanels.tsx` collects them, sorted by `order`. Panels read anything else from
 * `useChapter()`.
 */
export type ChapterPanel = {
  id: string
  /** Position in the tool rail, ascending. */
  order: number
  icon: LucideIcon
  /** Where it is reached: in the rail itself, under "More tools", or an entry on top of the rail that
   * opens above the text and is drawn there (the scene plan). */
  place?: 'more' | 'above'
  titleKey: (ctx: ChapterCtx) => string
  /** i18n key of a short explanation (info icon in the panel header) */
  tipKey?: (ctx: ChapterCtx) => string
  badge?: (ctx: ChapterCtx) => number
  /** Unsaved input that is not registered inside the panel */
  unsaved?: (ctx: ChapterCtx) => boolean
  when: (ctx: ChapterCtx) => boolean
  /** Stays mounted while Claude writes: it holds input that does not depend on the text. */
  keep?: boolean
  /** Left out only with `place: 'above'`. */
  render?: (ctx: ChapterCtx) => ReactNode
  /** Ctrl+K palette actions that open this panel while the chapter is open. */
  commands?: PaletteCommand[]
}

/** A fixed i18n key, for `titleKey` and `tipKey`. */
export const key = (k: string) => () => k
