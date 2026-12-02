import { useCallback, useEffect, useRef, useState, type DependencyList } from 'react'

/**
 * Loads data from the API when the component mounts and whenever `deps` change.
 * `error` holds the raw error for <ErrorMessage error={error} />; `reload` fetches again
 * (`loading` is true during the first load and during `reload`);
 * `setData` updates the local copy, e.g. with the response of a save.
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
  const start = useCallback(() => {
    const request = ++requestRef.current
    const current = () => request === requestRef.current
    return loadRef.current().then(
      (result) => {
        if (!current()) return
        setData(result)
        setError(null)
        setLoading(false)
      },
      (err: unknown) => {
        if (!current()) return
        setError(err)
        setLoading(false)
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

  return { data, setData, loading, error, setError, reload }
}

/**
 * State for user-triggered API calls (buttons, forms): `run` sets `busy`, clears and
 * catches `error`, and returns the result or undefined on failure.
 * Calls without a response (DELETE) cannot signal success through the result: put the
 * follow-up into the action instead, e.g. `run(async () => { await xApi.save(); await reload() })`.
 * Optional `key`: `run(action, 'save')` sets `busyKey` to 'save' while it runs, so several
 * buttons can share one error slot and still show which of them is working
 * (`busyKey === 'save' ? t('…working') : …`). For actions with separate error messages,
 * call `useAction()` once per action. `clearError()` hides the error, e.g. when a form is
 * closed; `setError` lets child components report their own errors into the same slot.
 */
export function useAction<K extends string = string>() {
  const [busyKey, setBusyKey] = useState<K | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const run = useCallback(async <T>(action: () => Promise<T>, key?: K): Promise<T | undefined> => {
    setBusy(true)
    setBusyKey(key ?? null)
    setError(null)
    try {
      return await action()
    } catch (err) {
      setError(err)
      return undefined
    } finally {
      setBusy(false)
      setBusyKey(null)
    }
  }, [])

  const clearError = useCallback(() => setError(null), [])

  return { run, busy, busyKey, error, setError, clearError }
}
