import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Settings } from 'lucide-react'
import SyncCard from '../components/SyncCard'
import SystemStatusCard from '../components/SystemStatusCard'
import { setUiLanguage, SUPPORTED_LANGUAGES } from '../i18n'
import type { Page } from '../page'
import { refreshSystemStatus } from '../systemStatus'
import { getTheme, setTheme, THEMES, type Theme } from '../theme'

export const page: Page = { path: '/settings', labelKey: 'nav.settings', descKey: 'navDesc.settings', icon: Settings, navOrder: 90, atBottom: true }

/** What applies to BookForge as a whole (M33); a book has its own settings. */
export default function SettingsPage() {
  const { t, i18n } = useTranslation()
  const [theme, setThemeState] = useState<Theme>(getTheme)
  useEffect(refreshSystemStatus, [])

  function chooseTheme(next: Theme) {
    setTheme(next)
    setThemeState(next)
  }

  return (
    <main>
      <h1>{t('nav.settings')}</h1>
      <p className="muted">{t('appSettings.intro')}</p>
      <section className="card">
        <h2>{t('appSettings.appearance')}</h2>
        <div className="row">
          <label>
            {t('theme.label')}
            <select value={theme} onChange={(e) => chooseTheme(e.target.value as Theme)}>
              {THEMES.map((value) => (
                <option key={value} value={value}>
                  {t(`theme.${value}`)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t('language.label')}
            <select value={i18n.language} onChange={(e) => setUiLanguage(e.target.value as (typeof SUPPORTED_LANGUAGES)[number])}>
              {SUPPORTED_LANGUAGES.map((value) => (
                <option key={value} value={value}>
                  {t(`language.${value}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>
      <SyncCard onSynced={refreshSystemStatus} />
      <SystemStatusCard />
    </main>
  )
}
