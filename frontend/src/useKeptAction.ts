import { useCallback, useEffect, useRef, useSyncExternalStore } from 'react'
import type { useAction } from './useApi'

type State = { busy: boolean; busyKey: string | null; error: unknown }
type View = { id: string; done: { current?: () => unknown } }

const IDLE: State = { busy: false, busyKey: null, error: null }

// Outside of React: a page opened again must know what an earlier view of it started
const states = new Map<string, State>()
const views = new Set<View>()
const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

function set(id: string, state: State) {
  states.set(id, state)
  listeners.forEach((listener) => listener())
}

const viewsOf = (id: string) => [...views].filter((view) => view.id === id)

/**
 * `useAction` for a request that goes on when its page is left (an export, a start): whoever comes back
 * sees that it still runs, or its error. `id` names the action and what it belongs to, e.g.
 * `export/<slug>`. An error goes once a page that showed it is left. `reload` runs after every success in
 * the view that is open then.
 */
export function useKeptAction<K extends string = string>(id: string, options?: { reload?: () => unknown }): ReturnType<typeof useAction<K>> {
  const state = useSyncExternalStore(
    subscribe,
    useCallback(() => states.get(id) ?? IDLE, [id]),
  )
  const done = useRef(options?.reload)
  useEffect(() => {
    done.current = options?.reload
  })

  useEffect(() => {
    const view = { id, done }
    views.add(view)
    return () => {
      views.delete(view)
      const seen = states.get(id)
      // Later: in development React closes and opens every view once
      setTimeout(() => {
        if (seen && !seen.busy && states.get(id) === seen && !viewsOf(id).length) states.delete(id)
      })
    }
  }, [id])

  const attempt = useCallback(
    async <T>(action: () => Promise<T>, key?: K): Promise<T> => {
      set(id, { busy: true, busyKey: key ?? null, error: null })
      try {
        const result = await action()
        await Promise.all(viewsOf(id).map((view) => view.done.current?.()))
        set(id, IDLE)
        return result
      } catch (error) {
        set(id, { ...IDLE, error })
        throw error
      }
    },
    [id],
  )

  const run = useCallback(
    <T>(action: () => Promise<T>, key?: K): Promise<T | undefined> => attempt(action, key).catch(() => undefined),
    [attempt],
  )

  const setError = useCallback((error: unknown) => set(id, { ...(states.get(id) ?? IDLE), error }), [id])
  const clearError = useCallback(() => setError(null), [setError])

  return { run, attempt, busy: state.busy, busyKey: state.busyKey as K | null, error: state.error, setError, clearError }
}
