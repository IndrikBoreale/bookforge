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
 */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const run = useCallback(async <T>(action: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true)
    setError(null)
    try {
      return await action()
    } catch (err) {
      setError(err)
      return undefined
    } finally {
      setBusy(false)
    }
  }, [])

  return { run, busy, error, setError }
}
