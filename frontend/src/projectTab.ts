import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import type { Project } from './api'
import type { PaletteCommand } from './paletteCommand'

export interface ProjectTabContext {
  project: Project
  slug: string
  setProject: (project: Project) => void
}

/**
 * A project tab registers itself by exporting `tab` from `components/<Name>Tab.tsx`.
 * `pages/ProjectPage.tsx` collects every export, sorted by `order`, into a NavLink and a Route.
 * `visible` only hides the NavLink; the route stays reachable.
 */
/** Tab groups in the project hero, in this order: write, review, publish, meta. */
export const TAB_GROUPS = ['write', 'review', 'publish', 'meta'] as const
export type TabGroup = (typeof TAB_GROUPS)[number]

export interface ProjectTab {
  /** Route path below `/projects/:slug/`. */
  path: string
  /** i18n key of the NavLink label. */
  labelKey: string
  /** i18n key of a one-line description: shown under the tab bar while the tab is open and in the palette. */
  descKey?: string
  /** Position in the tab bar, ascending. */
  order: number
  /** Group in the tab bar (`tabGroups.<group>` is its caption). */
  group: TabGroup
  /** lucide-react icon shown before the label. */
  icon: LucideIcon
  visible?: (project: Project) => boolean
  /** Actions in the Ctrl+K palette while the project is open. */
  commands?: PaletteCommand[]
  render: (ctx: ProjectTabContext) => ReactNode
}
