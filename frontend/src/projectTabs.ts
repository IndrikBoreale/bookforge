import type { ProjectTab } from './projectTab'

// Every components/*Tab.tsx that exports `tab` becomes a project tab (see projectTab.ts).
const modules = import.meta.glob<{ tab?: ProjectTab }>('./components/*Tab.tsx', { eager: true })

/** All project tabs, sorted by `order` (project page and command palette). */
export const TABS = Object.values(modules)
  .flatMap((module) => (module.tab ? [module.tab] : []))
  .sort((a, b) => a.order - b.order)
