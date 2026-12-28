import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { TranslationOverview } from '../translationApi'

/** The author's own rules a translation still has in the language of the original, until they are changed. */
export default function UntranslatedRules({ overview, settings }: { overview: TranslationOverview; settings: string }) {
  const { t } = useTranslation()
  const groups = [
    { label: t('settings.namingRules'), rules: overview.untranslated_naming_rules },
    { label: t('settings.custom'), rules: overview.untranslated_rules },
  ].filter(({ rules }) => rules.length > 0)
  if (!groups.length) return null
  return (
    <div className="hint warn" role="note">
      <strong>{t('translation.rulesLeft')}</strong>
      {groups.map(({ label, rules }) => (
        <div key={label}>
          {label}:
          <ul>
            {rules.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
        </div>
      ))}
      <p>
        {t('translation.rulesLeftHelp')} <Link to={settings}>{t('translation.toSettings')}</Link>
      </p>
    </div>
  )
}
