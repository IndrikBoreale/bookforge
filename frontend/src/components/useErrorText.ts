import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'

export function useErrorText() {
  const { t } = useTranslation()
  return (error: unknown): string => {
    if (error instanceof ApiError) {
      return t(`errors.${error.code}`, {
        ...error.params,
        defaultValue: t('errors.unknown'),
      } as Record<string, unknown>)
    }
    return t('errors.unknown')
  }
}
