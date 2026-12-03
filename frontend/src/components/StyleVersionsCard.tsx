import { useTranslation } from 'react-i18next'
import type { BookLanguage, Genre } from '../api'
import { retrainApi, type StyleModelVersions } from '../retrainApi'
import { ErrorMessage } from './ErrorMessage'
import { useAction, useApiData } from '../useApi'

type Props = { language: BookLanguage; genre: Genre; onChanged?: () => void }

/** Adapter versions of one language/genre with Activate and Roll back (M22). */
export default function StyleVersionsCard({ language, genre, onChanged }: Props) {
  const { t, i18n } = useTranslation()
  const { data, setData, error: loadError } = useApiData(() => retrainApi.versions(language, genre), [language, genre])
  const { run, busy, error: actionError } = useAction()
  const error = actionError ?? loadError
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  async function change(action: () => Promise<StyleModelVersions>) {
    const result = await run(action)
    if (result) {
      setData(result)
      onChanged?.()
    }
  }

  if (!data) return <ErrorMessage error={error} />
  return (
    <section className="card stack">
      <div className="row spread">
        <h3>{t('retrain.versions')}</h3>
        {data.previous && (
          <button className="small secondary" disabled={busy} onClick={() => void change(() => retrainApi.rollback(language, genre))}>
            {t('retrain.rollback', { version: data.previous === 'manual' ? t('retrain.manual') : data.previous })}
          </button>
        )}
      </div>
      <ErrorMessage error={error} />
      {data.versions.length === 0 ? (
        <p className="muted">{t('retrain.noVersions')}</p>
      ) : (
        <ul className="issue-list">
          {data.versions.map((v) => (
            <li key={v.id} className="row spread">
              <span>
                <strong>{v.manual ? t('retrain.manual') : v.id}</strong>{' '}
                <span className="muted">
                  {v.trained_at ? dateFmt.format(new Date(v.trained_at)) : '?'} ·{' '}
                  {t('retrain.examples', { n: v.train_examples ?? '?' })}
                </span>
                {v.active && <span className="badge">{t('retrain.active')}</span>}
              </span>
              {!v.active && (
                <button className="small secondary" disabled={busy} onClick={() => void change(() => retrainApi.activate(language, genre, v.id))}>
                  {t('retrain.activate')}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {data.reloaded === true && <p className="good">{t('retrain.reloaded')}</p>}
      {data.reloaded === false && <p className="muted">{t('retrain.restartHint')}</p>}
    </section>
  )
}
