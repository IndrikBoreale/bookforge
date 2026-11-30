import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { setUiLanguage, SUPPORTED_LANGUAGES, type UiLanguage } from './i18n'

type Health = {
  status: string
  version: string
  api_key_configured: boolean
  data_dir: string
}

export default function App() {
  const { t, i18n } = useTranslation()
  const [health, setHealth] = useState<Health | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setHealth)
      .catch(() => setOffline(true))
  }, [])

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>{t('app.title')}</h1>
          <p className="tagline">{t('app.tagline')}</p>
        </div>
        <label className="lang">
          {t('language.label')}
          <select
            value={i18n.language}
            onChange={(e) => setUiLanguage(e.target.value as UiLanguage)}
          >
            {SUPPORTED_LANGUAGES.map((lang) => (
              <option key={lang} value={lang}>
                {t(`language.${lang}`)}
              </option>
            ))}
          </select>
        </label>
      </header>

      <main>
        <section className="card">
          <h2>{t('status.heading')}</h2>
          <dl>
            <dt>{t('status.backend')}</dt>
            <dd className={offline ? 'bad' : 'good'}>
              {offline ? t('status.offline') : health ? `${t('status.online')} (v${health.version})` : '…'}
            </dd>
            {health && (
              <>
                <dt>{t('status.apiKey')}</dt>
                <dd className={health.api_key_configured ? 'good' : 'bad'}>
                  {health.api_key_configured ? t('status.configured') : t('status.missing')}
                </dd>
                <dt>{t('status.dataDir')}</dt>
                <dd>
                  <code>{health.data_dir}</code>
                </dd>
              </>
            )}
          </dl>
        </section>
      </main>
    </div>
  )
}
