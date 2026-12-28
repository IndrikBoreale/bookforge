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
 * `pages/ProjectPage.tsx` collects every export, sorted by `order`, into a Route;
 * the project header shows them as pages of their area (`components/AreaNav.tsx`).
 * `visible` only hides the link; the route stays reachable.
 */
/** Areas of a book in the project header, in this order. One without a visible page is hidden. */
export const AREAS = ['overview', 'plan', 'write', 'check', 'publish'] as const
export type Area = (typeof AREAS)[number]

export interface ProjectTab {
  /** Route path below `/projects/:slug/`. */
  path: string
  /** i18n key of the link's label. */
  labelKey: string
  /** i18n key of a one-line description: shown in the header while the page is open and in the palette. */
  descKey?: string
  /** Position in its area and in the palette, ascending; an area opens its first page. */
  order: number
  /** Area it belongs to (`areas.<area>` is the label); null: no area (settings, costs). */
  area: Area | null
  /** lucide-react icon in the palette. */
  icon: LucideIcon
  visible?: (project: Project) => boolean
  /** Actions in the Ctrl+K palette while the project is open. */
  commands?: PaletteCommand[]
  render: (ctx: ProjectTabContext) => ReactNode
}

/** The areas `project` has pages for, each with those pages. */
export function projectAreas(tabs: ProjectTab[], project: Project): { area: Area; pages: ProjectTab[] }[] {
  const visible = tabs.filter((tab) => tab.visible?.(project) ?? true)
  return AREAS.map((area) => ({ area, pages: visible.filter((tab) => tab.area === area) })).filter(({ pages }) => pages.length > 0)
}
