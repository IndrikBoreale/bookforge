import { useTranslation } from 'react-i18next'
import { STYLE_FAMILIES } from '../api'
import { useSystemStatus } from '../systemStatus'

/** Whether everything BookForge needs is there. It says only that there is a key, never which one. */
export default function SystemStatusCard() {
  const { t } = useTranslation()
  const { health, offline } = useSystemStatus()
  return (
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
            <dt>{t('status.languagetool')}</dt>
            <dd className={health.languagetool === 'ok' ? 'good' : 'bad'}>
              {health.languagetool === 'ok' ? t('status.ltOk') : t('status.ltMissing')}
            </dd>
            <dt>{t('status.styleModel')}</dt>
            <dd className={health.style_model === 'ok' ? 'good' : 'muted'}>
              {/* Only running models; there is one per family of related genres */}
              {STYLE_FAMILIES.filter((f) => health.style_models?.[f] === 'ok')
                .map((f) => t('status.styleModelPerGenre', { genre: t(`styleFamily.${f}`), state: t('status.ltOk') }))
                .join(' · ') || t('status.styleModelOff')}
            </dd>
            {health.unreadable_projects.length > 0 && (
              <>
                <dt>{t('status.unreadable')}</dt>
                <dd className="bad">{health.unreadable_projects.join(', ')}</dd>
              </>
            )}
            <dt>{t('status.dataDir')}</dt>
            <dd>
              <code>{health.data_dir}</code>
            </dd>
          </>
        )}
      </dl>
    </section>
  )
}
