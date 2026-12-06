import type { DependencyList } from 'react'
import type { CostAction } from './costsApi'
import { useCostEstimate } from './components/useCosts'
import { useAction, useApiData, usePolling } from './useApi'

export type JobOptions<T> = {
  /** Loads the job (or the feature state that contains it), like `useApiData`. */
  load: () => Promise<T>
  deps: DependencyList
  /** The feature's running check from its `*Api.ts`, e.g. `(s) => isBetaRunning(s)`. */
  isRunning: (data: NonNullable<T>) => boolean
  /** Poll interval while the job runs. */
  ms: number
  /** One poll step; defaults to reloading `load`. */
  tick?: () => unknown
  /** Runs once when the job stops running, e.g. to reload what the job changed. */
  onFinished?: () => void
  /** Cost estimate shown while the job is idle; `start` asks before exceeding the budget. */
  cost?: { slug: string; action: CostAction; chapter?: number; enabled?: boolean | ((data: NonNullable<T>) => boolean) }
  /** Own check before `start` (instead of the budget check of `cost`); false cancels. */
  confirm?: () => boolean
  /** A shared `useAction` (e.g. owned by the parent); defaults to an own one. */
  action?: ReturnType<typeof useAction>
}

/**
 * The job cycle of a background job: load it, poll while `isRunning`, show the cost
 * estimate (`hint`), confirm the budget and `start` it. `start(action, apply?)` runs the
 * call through `run` and then puts its result into the state with `apply` (when the call
 * returns the new job) or reloads. `error` is the list for <ErrorMessage>.
 */
export function useJob<T>(options: JobOptions<T>) {
  const { isRunning, cost: costOptions, confirm } = options
  const data = useApiData(options.load, options.deps)
  const running = data.data != null && isRunning(data.data as NonNullable<T>)
  const pollError = usePolling(running, options.tick ?? data.reload, options.ms, options.onFinished)
  const own = useAction()
  const action = options.action ?? own
  const enabled = costOptions?.enabled ?? true
  const cost = useCostEstimate(
    costOptions?.slug ?? '',
    costOptions?.action ?? 'review',
    costOptions?.chapter,
    !!costOptions && !running && (typeof enabled === 'function' ? data.data != null && enabled(data.data) : enabled),
  )

  async function start<R>(call: () => Promise<R>, apply?: (result: R) => void): Promise<R | undefined> {
    if (!(confirm ? confirm() : cost.confirmBudget())) return undefined
    const result = await action.run(call)
    if (result) {
      if (apply) apply(result)
      else await data.reload()
    }
    return result
  }

  return {
    job: data.data,
    setJob: data.setData,
    loading: data.loading,
    reload: data.reload,
    running,
    start,
    run: action.run,
    busy: action.busy,
    hint: cost.hint,
    pollError,
    error: [action.error, pollError, data.error],
  }
}
