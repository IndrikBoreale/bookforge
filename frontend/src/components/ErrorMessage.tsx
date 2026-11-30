import { useErrorText } from './useErrorText'

export function ErrorMessage({ error }: { error: unknown }) {
  const text = useErrorText()
  if (!error) return null
  return (
    <p className="error" role="alert">
      {text(error)}
    </p>
  )
}
