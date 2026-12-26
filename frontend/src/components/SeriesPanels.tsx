import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { type Project } from '../api'
import { projectsApi } from '../projectsApi'
import { seriesApi } from '../seriesApi'
import { useAction, useApiData } from '../useApi'
import { useEditForm } from '../useEditForm'
import { useOpenIds } from '../useOpenForms'
import { ErrorMessage } from './ErrorMessage'
import { ImportProgress } from './SeriesImportForm'
import VoiceProfile from './VoiceProfile'

/** Shown above the tabs of a volume: series link and the settings it overrides. */
export function SeriesBanner({
  project,
  onChanged,
}: {
  project: Project
  onChanged: (p: Project) => void
}) {
  const { t } = useTranslation()
  const series = project.series
  // Until the series is loaded (or if that fails) the link shows the series slug.
  const { data: seriesDetail } = useApiData(
    () => (series ? seriesApi.get(series) : Promise.resolve(null)),
    [series],
  )
  const title = seriesDetail?.title ?? series ?? ''
  const { run, error } = useAction()

  if (!series) return null

  async function act(action: () => Promise<unknown>) {
    await run(async () => {
      await action()
      onChanged(await projectsApi.getProject(project.slug))
    })
  }

  const fields = project.series_overrides.map((f) => t(`series.field.${f}`)).join(', ')
  return (
    <div className="hint">
      <p>
        {t('series.volumeOf', { number: project.volume })}{' '}
        <Link to={`/series/${encodeURIComponent(series)}`}>{title}</Link>. {t('series.sharedHint')}
      </p>
      {/* A plot variant only reads its original's series */}
      {project.series_overrides.length > 0 && !project.variant_of && (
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
      {project.imported && <ImportProgress slug={project.slug} />}
      <ErrorMessage error={error} />
    </div>
  )
}

/** The description of a series entry that only this volume uses. */
function OverrideForm({ description, onSave, onCancel }: { description: string; onSave: (text: string) => Promise<unknown>; onCancel: () => void }) {
  const { t } = useTranslation()
  const { values, edit, busy, form } = useEditForm({ text: description }, ({ text }) => onSave(text))
  return (
    <form {...form} className="stack">
      <textarea
        rows={3}
        aria-label={t('series.overrideForVolume')}
        value={values.text}
        onChange={(e) => edit({ text: e.target.value })}
      />
      <div className="row">
        <button type="submit" className="small" disabled={busy}>
          {t('common.save')}
        </button>
        <button type="button" className="small secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
    </form>
  )
}

/** Series Bible entries as a volume sees them, with per-volume overrides. */
export function SeriesBiblePanel({ project }: { project: Project }) {
  const { t } = useTranslation()
  const editing = useOpenIds<number>()
  const [notice, setNotice] = useState('')
  const series = project.series
  // A plot variant sees the entries but changes none of them
  const readOnly = !!project.variant_of
  const { data, error: loadError, reload } = useApiData(
    () => (series ? seriesApi.volumeBible(series, project.slug) : Promise.resolve([])),
    [series, project.slug],
  )
  const entities = data ?? []
  const { run, attempt, error: actionError } = useAction({ reload })
  const error = [actionError, loadError]

  if (!series) return null

  async function promote() {
    const result = await run(() => seriesApi.promoteAll(series!, project.slug))
    if (!result) return
    setNotice(
      t('series.promoted', { count: result.promoted.length }) +
        (result.conflicts.length ? ' ' + t('series.promoteConflicts', { names: result.conflicts.join(', ') }) : ''),
    )
  }

  return (
    <section className="card">
      <h2>{t('series.bibleHeading')}</h2>
      <p className="muted">{readOnly ? t('variants.seriesReadOnly') : t('series.volumeBibleIntro')}</p>
      <div className="row">
        {!readOnly && (
          <button className="secondary" onClick={() => void promote()}>
            {t('series.promoteAll')}
          </button>
        )}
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
              {editing.isOpen(e.id) ? (
                <OverrideForm
                  description={e.description}
                  onSave={async (text) => {
                    await attempt(() => seriesApi.setOverride(series, e.id, project.slug, text))
                    editing.close(e.id)
                  }}
                  onCancel={() => editing.close(e.id)}
                />
              ) : (
                <>
                  {e.description && <p>{e.description}</p>}
                  {e.override_from && e.base_description && (
                    <blockquote>
                      {t('series.baseDescription')}: {e.base_description}
                    </blockquote>
                  )}
                  {!readOnly && (
                    <div className="row">
                      <button className="small secondary" onClick={() => editing.open(e.id)}>
                        {t('series.overrideForVolume')}
                      </button>
                      {e.override_from === project.slug && (
                        <button
                          className="small danger"
                          onClick={() => void run(() => seriesApi.deleteOverride(series, e.id, project.slug))}
                        >
                          {t('series.removeOverride')}
                        </button>
                      )}
                    </div>
                  )}
                </>
              )}
              {e.type === 'character' && (
                <VoiceProfile
                  slug={project.slug}
                  entity={{ ...e, id: -e.id }}
                  onSave={
                    readOnly
                      ? undefined
                      : async (voice) => {
                          await seriesApi.updateEntity(series, e.id, { voice })
                          await reload()
                        }
                  }
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
