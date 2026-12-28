import { useEffect, useRef, type DependencyList } from 'react'
import { useApiData } from './useApi'

/** Requests that follow each other closely (a save and what it reloads) count as one. */
const SETTLE_MS = 300

const listeners = new Set<() => void>()
let timer: ReturnType<typeof setTimeout> | undefined

/** Money may have been spent, or what counts has changed (a budget, the volumes of a series): the
 * shown costs load again. `api.ts` calls it after every request that is not a GET and after every
 * stream, `JobTray` when a background job has ended or the backend has recorded a call meanwhile. The
 * export page checks the book again then, as the same requests and jobs change it. */
export function costsMayHaveChanged() {
  clearTimeout(timer)
  timer = setTimeout(() => listeners.forEach((listener) => listener()), SETTLE_MS)
}

/** Runs `onUpdate` whenever costs may have changed. */
export function useCostUpdates(onUpdate: () => unknown) {
  const latest = useRef(onUpdate)
  useEffect(() => {
    latest.current = onUpdate
  })
  useEffect(() => {
    const listener = () => void latest.current()
    listeners.add(listener)
    return () => void listeners.delete(listener)
  }, [])
}

/** `useApiData` for costs that stay up to date while they are shown. If loading fails, `data`
 * keeps the last amounts; it is null as long as there are none: show a dash then, never 0. */
export function useLiveCosts<T>(load: () => Promise<T>, deps: DependencyList) {
  const costs = useApiData(load, deps)
  useCostUpdates(costs.reload)
  return costs
}
