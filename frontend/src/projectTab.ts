import type { ReactNode } from 'react'
import type { Project } from './api'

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
export interface ProjectTab {
  /** Route path below `/projects/:slug/`. */
  path: string
  /** i18n key of the NavLink label. */
  labelKey: string
  /** Position in the tab bar, ascending. */
  order: number
  visible?: (project: Project) => boolean
  render: (ctx: ProjectTabContext) => ReactNode
}
