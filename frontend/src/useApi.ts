import { useCallback, useEffect, useRef, useState, type DependencyList, type SetStateAction } from 'react'

/**
 * Loads data from the API when the component mounts and whenever `deps` change.
 * `error` holds the raw error for <ErrorMessage error={error} />; `reload` fetches again
 * (`loading` is true during the first load and during `reload`) and never rejects: it resolves to
 * false if it failed;
 * `setData` updates the local copy, e.g. with the response of a save, and drops loads still running.
 * Responses of outdated loads (deps changed meanwhile) are ignored.
 */
export function useApiData<T>(load: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const loadRef = useRef(load)
  const requestRef = useRef(0)

  useEffect(() => {
    loadRef.current = load
  })

  // Starts a load; only the latest request may update the state.
  const start = useCallback((): Promise<boolean | undefined> => {
    const request = ++requestRef.current
    const current = () => request === requestRef.current
    return loadRef.current().then(
      (result) => {
        if (!current()) return undefined
        setData(result)
        setError(null)
        setLoading(false)
        return true
      },
      (err: unknown) => {
        if (!current()) return undefined
        setError(err)
        setLoading(false)
        return false
      },
    )
  }, [])

  const reload = useCallback(() => {
    setLoading(true)
    return start()
  }, [start])

  useEffect(() => {
    void start()
    // `deps` stands for everything `load` reads, like the deps of useEffect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  // A local update (e.g. the job a start call returned) is newer than any load still running.
  const set = useCallback((value: SetStateAction<T | null>) => {
    requestRef.current++
    setData(value)
    setLoading(false)
  }, [])

  return { data, setData: set, loading, error, setError, reload }
}

/**
 * State for user-triggered API calls (buttons, forms): `run` sets `busy`, clears and
 * catches `error`, and returns the result or undefined on failure.
 * Pass `{ reload }` (usually `reload` of a `useApiData`) to reload after every successful
 * `run`, before it returns; a failed action skips the reload. Without the option, put a
 * follow-up into the action, e.g. `run(async () => { await xApi.save(); await reload() })`.
 * Calls without a response (DELETE) cannot signal success through the result.
 * `attempt` is `run` for callers that need the failure: it shows the error as well, but rejects.
 * Optional `key`: `run(action, 'save')` sets `busyKey` to 'save' while it runs, so several
 * buttons can share one error slot and still show which of them is working
 * (`busyKey === 'save' ? t('…working') : …`). For actions with separate error messages,
 * call `useAction()` once per action. `clearError()` hides the error, e.g. when a form is
 * closed; `setError` lets child components report their own errors into the same slot.
 */
export function useAction<K extends string = string>(options?: { reload?: () => unknown }) {
  const [busyKey, setBusyKey] = useState<K | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const reloadRef = useRef(options?.reload)

  useEffect(() => {
    reloadRef.current = options?.reload
  })

  const attempt = useCallback(async <T>(action: () => Promise<T>, key?: K): Promise<T> => {
    setBusy(true)
    setBusyKey(key ?? null)
    setError(null)
    try {
      const result = await action()
      await reloadRef.current?.()
      return result
    } catch (err) {
      setError(err)
      throw err
    } finally {
      setBusy(false)
      setBusyKey(null)
    }
  }, [])

  const run = useCallback(
    <T>(action: () => Promise<T>, key?: K): Promise<T | undefined> => attempt(action, key).catch(() => undefined),
    [attempt],
  )

  const clearError = useCallback(() => setError(null), [])

  return { run, attempt, busy, busyKey, error, setError, clearError }
}

/**
 * Calls `tick` every `ms` milliseconds while `active` is true (a job runs), usually
 * `reload` of a `useApiData` or a status call that updates it. `onFinished` runs once when
 * `active` turns false again. Returns the error of the last failed tick (null after a
 * successful one) for <ErrorMessage>.
 */
export function usePolling(active: boolean, tick: () => unknown, ms: number, onFinished?: () => void) {
  const [error, setError] = useState<unknown>(null)
  const tickRef = useRef(tick)
  const finishedRef = useRef(onFinished)
  const wasActive = useRef(false)

  useEffect(() => {
    tickRef.current = tick
    finishedRef.current = onFinished
  })

  useEffect(() => {
    if (wasActive.current && !active) finishedRef.current?.()
    wasActive.current = active
    if (!active) return
    const timer = setInterval(async () => {
      try {
        await tickRef.current()
        setError(null)
      } catch (err) {
        setError(err)
      }
    }, ms)
    return () => clearInterval(timer)
  }, [active, ms])

  return error
}
