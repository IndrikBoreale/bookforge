import { useErrorText } from './useErrorText'

/**
 * Shows an error as translated text, nothing when there is none.
 * `error` may be a list (e.g. `[action.error, data.error]`): the first one that is set is shown.
 */
export function ErrorMessage({ error }: { error: unknown }) {
  const text = useErrorText()
  const shown = Array.isArray(error) ? error.find(Boolean) : error
  if (!shown) return null
  return (
    <p className="error" role="alert">
      {text(shown)}
    </p>
  )
}
