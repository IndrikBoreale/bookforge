import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, type Project } from '../api'
import { seriesApi, type VolumeEntity } from '../seriesApi'
import { ErrorMessage } from './ErrorMessage'

/** Shown above the tabs of a volume: series link and the settings it overrides. */
export function SeriesBanner({
  project,
  onChanged,
}: {
  project: Project
  onChanged: (p: Project) => void
}) {
  const { t } = useTranslation()
  const [title, setTitle] = useState(project.series ?? '')
  const [error, setError] = useState<unknown>(null)
  const series = project.series

  useEffect(() => {
    if (series) seriesApi.get(series).then((s) => setTitle(s.title)).catch(() => undefined)
  }, [series])

  if (!series) return null

  async function act(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      onChanged(await api.getProject(project.slug))
    } catch (err) {
      setError(err)
    }
  }

  const fields = project.series_overrides.map((f) => t(`series.field.${f}`)).join(', ')
  return (
    <div className="hint">
      <p>
        {t('series.volumeOf', { number: project.volume })}{' '}
        <Link to={`/series/${encodeURIComponent(series)}`}>{title}</Link>. {t('series.sharedHint')}
      </p>
      {project.series_overrides.length > 0 && (
        <div className="row">
          <span>{t('series.ownSettings', { fields })}</span>
          <button className="small secondary" onClick={() => void act(() => seriesApi.reset(series, project.slug))}>
            {t('series.resetOverrides')}
          </button>
          <button
            className="small secondary"
            onClick={() => {
              if (!confirm(t('series.confirmAdopt'))) return
              void act(() => seriesApi.adopt(series, project.slug))
            }}
          >
            {t('series.adoptOverrides')}
          </button>
        </div>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}

/** Series Bible entries as a volume sees them, with per-volume overrides. */
export function SeriesBiblePanel({ project }: { project: Project }) {
  const { t } = useTranslation()
  const [entities, setEntities] = useState<VolumeEntity[]>([])
  const [editing, setEditing] = useState<number | null>(null)
  const [text, setText] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState<unknown>(null)
  const series = project.series

  const reload = useCallback(() => {
    if (!series) return
    seriesApi.volumeBible(series, project.slug).then(setEntities).catch(setError)
  }, [series, project.slug])

  useEffect(() => {
    reload()
  }, [reload])

  if (!series) return null

  async function act(action: () => Promise<unknown>) {
    setError(null)
    try {
      await action()
      setEditing(null)
      reload()
    } catch (err) {
      setError(err)
    }
  }

  async function promote() {
    setError(null)
    try {
      const result = await seriesApi.promoteAll(series!, project.slug)
      setNotice(
        t('series.promoted', { count: result.promoted.length }) +
          (result.conflicts.length ? ' ' + t('series.promoteConflicts', { names: result.conflicts.join(', ') }) : ''),
      )
      reload()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <section className="card">
      <h2>{t('series.bibleHeading')}</h2>
      <p className="muted">{t('series.volumeBibleIntro')}</p>
      <div className="row">
        <button className="secondary" onClick={() => void promote()}>
          {t('series.promoteAll')}
        </button>
        <Link to={`/series/${encodeURIComponent(series)}`}>{t('series.openSeries')}</Link>
      </div>
      {notice && <p className="muted">{notice}</p>}
      <ErrorMessage error={error} />
      {entities.length === 0 ? (
        <p className="muted">{t('bible.empty')}</p>
      ) : (
        <ul className="entity-list">
          {entities.map((e) => (
            <li key={e.id}>
              <div className="entity-head">
                <span className="badge">{t(`entityType.${e.type}`)}</span>
                <strong>{e.name}</strong>
                {e.aliases.length > 0 && <span className="muted">({e.aliases.join(', ')})</span>}
                <span className="badge">{t('series.fromVolume', { number: e.first_volume })}</span>
                {e.override_from && (
                  <span className="badge proposed">
                    {e.override_from === project.slug ? t('series.overriddenHere') : t('series.overriddenEarlier')}
                  </span>
                )}
              </div>
              {editing === e.id ? (
                <div className="stack">
                  <textarea rows={3} value={text} onChange={(ev) => setText(ev.target.value)} />
                  <div className="row">
                    <button
                      className="small"
                      onClick={() => void act(() => seriesApi.setOverride(series, e.id, project.slug, text))}
                    >
                      {t('common.save')}
                    </button>
                    <button className="small secondary" onClick={() => setEditing(null)}>
                      {t('common.cancel')}
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  {e.description && <p>{e.description}</p>}
                  {e.override_from && e.base_description && (
                    <blockquote>
                      {t('series.baseDescription')}: {e.base_description}
                    </blockquote>
                  )}
                  <div className="row">
                    <button
                      className="small secondary"
                      onClick={() => {
                        setText(e.description)
                        setEditing(e.id)
                      }}
                    >
                      {t('series.overrideForVolume')}
                    </button>
                    {e.override_from === project.slug && (
                      <button
                        className="small danger"
                        onClick={() => void act(() => seriesApi.deleteOverride(series, e.id, project.slug))}
                      >
                        {t('series.removeOverride')}
                      </button>
                    )}
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
