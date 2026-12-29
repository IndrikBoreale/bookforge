import type { ComponentType } from 'react'
import type { Page } from './page'

// Every pages/*.tsx that exports `page` becomes a route (see page.ts).
const modules = import.meta.glob<{ default: ComponentType; page?: Page }>('./pages/*.tsx', { eager: true })

/** All top-level pages with their component (routes in App.tsx). */
export const PAGES = Object.values(modules).flatMap((module) =>
  module.page ? [{ ...module.page, Component: module.default }] : [],
)

/** Pages with `navOrder`: sidebar nav and command palette. */
export const NAV = PAGES.flatMap((page) =>
  page.navOrder === undefined ? [] : [{ to: page.path, labelKey: page.labelKey, descKey: page.descKey, icon: page.icon, order: page.navOrder, atBottom: page.atBottom }],
).sort((a, b) => a.order - b.order)

const PALETTE_EVENT = 'bookforge:palette'

/** Opens the command palette (sidebar search entry). */
export function openPalette() {
  window.dispatchEvent(new Event(PALETTE_EVENT))
}

export function onOpenPalette(handler: () => void) {
  window.addEventListener(PALETTE_EVENT, handler)
  return () => window.removeEventListener(PALETTE_EVENT, handler)
}
