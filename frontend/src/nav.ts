import { Coins, FolderOpen, GraduationCap, Library, Sparkles, type LucideIcon } from 'lucide-react'

/** Top-level pages: sidebar nav and command palette. */
export const NAV: { to: string; labelKey: string; icon: LucideIcon }[] = [
  { to: '/', labelKey: 'nav.projects', icon: FolderOpen },
  { to: '/library', labelKey: 'nav.library', icon: Library },
  { to: '/learning', labelKey: 'nav.learning', icon: GraduationCap },
  { to: '/style-model', labelKey: 'nav.styleModel', icon: Sparkles },
  { to: '/costs', labelKey: 'costs.nav', icon: Coins },
]

const PALETTE_EVENT = 'bookforge:palette'

/** Opens the command palette (sidebar search entry). */
export function openPalette() {
  window.dispatchEvent(new Event(PALETTE_EVENT))
}

export function onOpenPalette(handler: () => void) {
  window.addEventListener(PALETTE_EVENT, handler)
  return () => window.removeEventListener(PALETTE_EVENT, handler)
}
