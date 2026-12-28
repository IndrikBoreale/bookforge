import { useContext, useLayoutEffect, useMemo, useRef, type ReactNode } from 'react'
import { FormRegistryContext, type FormRegistry } from '../../useUnsavedInput'

/**
 * Tells whether a form inside holds unsaved input, so a closed section can say so. The forms are
 * registered with the app's one guard as before.
 */
export default function InputScope({ onChange, children }: { onChange: (unsaved: boolean) => void; children: ReactNode }) {
  const outer = useContext(FormRegistryContext)
  const dirty = useRef(new Set<string>())
  const latest = useRef(onChange)
  useLayoutEffect(() => {
    latest.current = onChange
  })
  const registry = useMemo<FormRegistry>(() => {
    const mark = (id: string, unsaved: boolean) => {
      const before = dirty.current.size > 0
      if (unsaved) dirty.current.add(id)
      else dirty.current.delete(id)
      if (dirty.current.size > 0 !== before) latest.current(!before)
    }
    return {
      ...outer,
      report: (id, pathname, form) => {
        outer.report(id, pathname, form)
        mark(id, form.dirty)
      },
      remove: (id) => {
        outer.remove(id)
        mark(id, false)
      },
    }
  }, [outer])
  return <FormRegistryContext value={registry}>{children}</FormRegistryContext>
}
