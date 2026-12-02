import { useTranslation } from 'react-i18next'

type Props = { category: string; severity: string; source: string }

/** Category, severity and (for threads, setups and state conflicts) source of a fixable issue (M20). */
export default function IssueBadges({ category, severity, source }: Props) {
  const { t } = useTranslation()
  // State conflicts keep the category of the state check (M12)
  const label = t(`findingCategory.${category}`, {
    defaultValue: t(`timeline.conflict.${category}`, { defaultValue: category }),
  })
  return (
    <>
      <span className="badge">{label}</span>
      <span className={`badge severity-${severity}`}>{t(`severity.${severity}`, { defaultValue: severity })}</span>
      {source !== 'review' && <span className="badge">{t(`autofix.source.${source}`, { defaultValue: source })}</span>}
    </>
  )
}
