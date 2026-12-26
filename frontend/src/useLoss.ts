import { useTranslation } from 'react-i18next'
import { useUnsaved, type UnsavedInput } from './useUnsavedInput'

/** One confirm() for everything an action has to ask, parts that do not apply left out; true without any. */
export function ask(...parts: string[]) {
  const question = parts.filter(Boolean).join('\n\n')
  return !question || window.confirm(question)
}

/**
 * For an action on the page that replaces input: `loss('replacesAnswer', scope)` is the warning
 * (`leave.<key>`) if a form of that `scope` holds unsaved input, else ''. Ask it together with what the
 * action asks anyway (`ask`), so there is never a second question, and lock the form until the answer is there.
 */
export function useLoss() {
  const { t } = useTranslation()
  const unsaved = useUnsaved()
  return (key: string, scope: string | ((input: UnsavedInput) => boolean)) =>
    unsaved(typeof scope === 'string' ? (input) => input.scope === scope : scope) ? t(`leave.${key}`) : ''
}
