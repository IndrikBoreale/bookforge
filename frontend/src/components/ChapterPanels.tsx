import type { ChapterPanel } from './chapterPanel'
import type { ChapterCtx } from './chapterContext'

export type { ChapterPanel } from './chapterPanel'

// Every components/chapterPanels/*.tsx that exports `panel` becomes a rail tab (see chapterPanel.ts).
const modules = import.meta.glob<{ panel?: ChapterPanel }>('./chapterPanels/*.tsx', { eager: true })

/** Rail tabs in display order. */
export const PANELS: ChapterPanel[] = Object.values(modules)
  .flatMap((module) => (module.panel ? [module.panel] : []))
  .sort((a, b) => a.order - b.order)

/** The rail tabs that apply to the current chapter. */
export const panelsFor = (ctx: ChapterCtx) => PANELS.filter((panel) => panel.when(ctx))
