import { useEffect } from 'react'
import { backupApi } from './backupApi'
import { useApiData, usePolling } from './useApi'
import { useComeBack } from './useComeBack'

/** While an approval or its steps run, one of which is the backup */
const POLL_MS = 3_000

const listeners = new Set<() => void>()

/** After an action of this page that makes a backup, starts one, or changes whether there are any. */
export const backupStatusChanged = () => [...listeners].forEach((listener) => listener())

/**
 * The last automatic backup of the project, if it failed and none worked since. The backup follows
 * the answer to an approval, so the page asks until the steps after it have ended; otherwise only after
 * `backupStatusChanged` and when the author comes back to the tab. A failed request keeps what is known.
 */
export function useBackupFailure(slug: string) {
  const { data, reload } = useApiData(() => backupApi.status(slug), [slug])
  usePolling(!!data?.running, reload, POLL_MS)
  useComeBack(reload)
  useEffect(() => {
    const listener = () => void reload()
    listeners.add(listener)
    return () => void listeners.delete(listener)
  }, [reload])
  return data?.failure ?? null
}
