import type { LucideIcon } from 'lucide-react'

/**
 * A top-level page: every `pages/*.tsx` that exports `page` (and a default component)
 * becomes a route in `App.tsx` (collected in `src/nav.ts`). With `navOrder` it also shows
 * up in the sidebar nav and the command palette, sorted by `navOrder`; then `labelKey`
 * (i18n key) and `icon` (lucide-react) are required. Pages without `navOrder` (a project,
 * a series) are only reached through links. `descKey` (i18n key) is a one-line description
 * shown as the page's subtitle in the command palette. `atBottom` puts it at the bottom of the
 * sidebar.
 */
export type Page =
  | { path: string; navOrder?: undefined; labelKey?: undefined; icon?: undefined; atBottom?: undefined }
  | { path: string; navOrder: number; labelKey: string; icon: LucideIcon; descKey?: string; atBottom?: boolean }
