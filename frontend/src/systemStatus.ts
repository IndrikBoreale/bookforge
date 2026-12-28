import { useSyncExternalStore } from 'react'
import { syncApi, type SyncStatus } from './syncApi'
import { systemApi, type Health } from './systemApi'

/** What the home page, the settings and the mark in the sidebar show, loaded once for all of them. */
type Status = { health: Health | null; offline: boolean; sync: SyncStatus | null }

/** The spell check is optional: it only counts as a fault on a computer where it has run before. */
const SPELL_CHECK_SEEN = 'bookforge.spellcheck-seen'
const BUSY_MS = 5000

let status: Status = { health: null, offline: false, sync: null }
let running: Promise<void> | null = null
let timer: ReturnType<typeof setTimeout> | undefined
const listeners = new Set<() => void>()

async function load() {
  const [health, sync] = await Promise.allSettled([systemApi.health(), syncApi.syncStatus()])
  status = {
    health: health.status === 'fulfilled' ? health.value : null,
    offline: health.status === 'rejected',
    // A failed request keeps what is known
    sync: sync.status === 'fulfilled' ? sync.value : status.sync,
  }
  if (status.health?.languagetool === 'ok') remember()
  listeners.forEach((listener) => listener())
  // At the start the backend fetches in the background: only then is it known whether that worked
  clearTimeout(timer)
  if (status.sync?.state === 'busy') timer = setTimeout(refreshSystemStatus, BUSY_MS)
}

/** Loads the status again; several requests at the same time count as one. */
export function refreshSystemStatus() {
  running ??= load().finally(() => (running = null))
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

export const useSystemStatus = () => useSyncExternalStore(subscribe, () => status)

/** Nothing works without it; the offline demo needs none and says it has one. */
export const keyMissing = ({ health }: Status) => !!health && !health.api_key_configured

/** Something in the settings needs the author's attention. */
export const hasFault = (s: Status) =>
  s.offline ||
  keyMissing(s) ||
  // Switched off, an old error of it no longer matters
  !!(s.sync?.configured && s.sync.last_error) ||
  !!s.health?.unreadable_projects.length ||
  (s.health?.languagetool === 'unavailable' && seen())

function remember() {
  try {
    localStorage.setItem(SPELL_CHECK_SEEN, '1')
  } catch {
    // localStorage not available
  }
}

function seen() {
  try {
    return localStorage.getItem(SPELL_CHECK_SEEN) === '1'
  } catch {
    return false
  }
}
