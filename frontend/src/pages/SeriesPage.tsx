import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ENTITY_TYPES, type EntityType } from '../bibleApi'
import { projectsApi } from '../projectsApi'
import { ErrorMessage } from '../components/ErrorMessage'
import SeriesImportForm, { ImportProgress } from '../components/SeriesImportForm'
import { useAction, useApiData } from '../useApi'
import Skeleton from '../components/ui/Skeleton'
import {
  seriesApi,
  type SeriesDetail,
  type SeriesEntity,
  type SeriesEntityInput,
  type VolumeInfo,
} from '../seriesApi'

const emptyEntity = (): SeriesEntityInput => ({
  type: 'character',
  name: '',
  aliases: [],
  description: '',
  first_volume: 1,
})

function VolumeRow({
  series,
  volume,
  onUpdate,
}: {
  series: SeriesDetail
  volume: VolumeInfo
  onUpdate: (action: () => Promise<SeriesDetail | null>) => Promise<void>
}) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const [summary, setSummary] = useState(volume.summary)
  // Errors are shown by the page; `track` only marks this row as busy.
  const { run: track, busy } = useAction()
  const last = series.volumes.length

  async function run(action: () => Promise<SeriesDetail | null>) {
    await track(() => onUpdate(action))
  }

  function move(delta: number) {
    const order = [...series.volumes]
    const i = volume.number - 1
    ;[order[i], order[i + delta]] = [order[i + delta], order[i]]
    void run(() => seriesApi.update(series.slug, { volumes: order }))
  }

  return (
    <li>
      <div className="library-head">
        <span className="badge">{t('series.volumeNumber', { number: volume.number })}</span>
        <Link to={`/projects/${encodeURIComponent(volume.slug)}`}>{volume.title}</Link>
        <span className="muted">
          {t('series.chapterCount', { approved: volume.approved, total: volume.chapters })}
        </span>
        {volume.overrides.length > 0 && (
          <span className="badge">
            {t('series.overrides', {
              fields: volume.overrides.map((f) => t(`series.field.${f}`)).join(', '),
            })}
          </span>
        )}
      </div>
      {editing ? (
        <div className="stack">
          <textarea rows={6} value={summary} onChange={(e) => setSummary(e.target.value)} />
          <div className="row">
            <button
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const s = await seriesApi.setSummary(series.slug, volume.slug, summary)
                  setEditing(false)
                  return s
                })
              }
            >
              {t('common.save')}
            </button>
            <button className="secondary" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </button>
          </div>
        </div>
      ) : volume.summary ? (
        <blockquote className="preview">{volume.summary}</blockquote>
      ) : (
        <p className="muted">{t('series.noSummary')}</p>
      )}
      {volume.summary_outdated && <p className="hint">{t('series.summaryOutdated')}</p>}
      {volume.imported && <ImportProgress slug={volume.slug} onDone={() => void run(() => seriesApi.get(series.slug))} />}
      <div className="row">
        <button
          className="small"
          disabled={busy || volume.approved === 0}
          onClick={() => void run(() => seriesApi.generateSummary(series.slug, volume.slug))}
        >
          {busy ? t('series.generating') : t('series.generateSummary')}
        </button>
        <button
          className="small secondary"
          onClick={() => {
            setSummary(volume.summary)
            setEditing(true)
          }}
        >
          {t('series.editSummary')}
        </button>
        <button className="small secondary" disabled={busy || volume.number === 1} onClick={() => move(-1)}>
          ↑
        </button>
        <button className="small secondary" disabled={busy || volume.number === last} onClick={() => move(1)}>
          ↓
        </button>
        <button
          className="small danger"
          disabled={busy}
          onClick={() => {
            if (!confirm(t('series.confirmRemoveVolume', { title: volume.title }))) return
            void run(async () => {
              await seriesApi.removeVolume(series.slug, volume.slug)
              return seriesApi.get(series.slug)
            })
          }}
        >
          {t('series.removeVolume')}
        </button>
      </div>
    </li>
  )
}

function SeriesBible({ series }: { series: SeriesDetail }) {
  const { t } = useTranslation()
  const { data, error: loadError, reload } = useApiData(() => seriesApi.bible(series.slug), [series.slug])
  const entities = data ?? []
  const [editingId, setEditingId] = useState<number | 'new' | null>(null)
  const [draft, setDraft] = useState<SeriesEntityInput>(emptyEntity())
  const [aliasText, setAliasText] = useState('')
  const { run, error: actionError, clearError } = useAction()
  const error = actionError ?? loadError

  const titleOf = (slug: string) =>
    series.volume_info.find((v) => v.slug === slug)?.title ?? slug

  function startEdit(entity: SeriesEntity | null) {
    clearError()
    setDraft(entity ? { ...entity } : emptyEntity())
    setAliasText(entity ? entity.aliases.join(', ') : '')
    setEditingId(entity ? entity.id : 'new')
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    const payload = {
      ...draft,
      aliases: aliasText
        .split(',')
        .map((a) => a.trim())
        .filter(Boolean),
    }
    await run(async () => {
      if (editingId === 'new') await seriesApi.createEntity(series.slug, payload)
      else if (editingId !== null) await seriesApi.updateEntity(series.slug, editingId, payload)
      setEditingId(null)
      await reload()
    })
  }

  async function remove(entity: SeriesEntity) {
    if (!confirm(t('bible.confirmDelete', { name: entity.name }))) return
    await run(async () => {
      await seriesApi.deleteEntity(series.slug, entity.id)
      await reload()
    })
  }

  return (
    <section className="card">
      <h2>{t('series.bibleHeading')}</h2>
      <p className="muted">{t('series.bibleIntro')}</p>
      <button onClick={() => startEdit(null)}>{t('bible.add')}</button>
      <ErrorMessage error={error} />
      {editingId !== null && (
        <form className="stack entity-form" onSubmit={save}>
          <div className="row">
            <label>
              {t('bible.type')}
              <select
                value={draft.type}
                onChange={(e) => setDraft({ ...draft, type: e.target.value as EntityType })}
              >
                {ENTITY_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {t(`entityType.${type}`)}
                  </option>
                ))}
              </select>
            </label>
            <label className="grow">
              {t('bible.name')}
              <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} required />
            </label>
            <label>
              {t('series.firstVolume')}
              <input
                type="number"
                min={1}
                value={draft.first_volume}
                onChange={(e) => setDraft({ ...draft, first_volume: Number(e.target.value) || 1 })}
              />
            </label>
          </div>
          <label>
            {t('bible.aliases')}
            <input value={aliasText} onChange={(e) => setAliasText(e.target.value)} />
          </label>
          <label>
            {t('bible.description')}
            <textarea
              rows={3}
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            />
          </label>
          <div className="row">
            <button type="submit">{t('common.save')}</button>
            <button type="button" className="secondary" onClick={() => setEditingId(null)}>
              {t('common.cancel')}
            </button>
          </div>
        </form>
      )}
      {entities.length === 0 ? (
        <p className="muted">{t('bible.empty')}</p>
      ) : (
        <ul className="entity-list">
          {entities.map((entity) => (
            <li key={entity.id}>
              <div className="entity-head">
                <span className="badge">{t(`entityType.${entity.type}`)}</span>
                <strong>{entity.name}</strong>
                {entity.aliases.length > 0 && <span className="muted">({entity.aliases.join(', ')})</span>}
                <span className="badge">{t('series.fromVolume', { number: entity.first_volume })}</span>
              </div>
              {entity.description && <p>{entity.description}</p>}
              {entity.overrides.map((o) => (
                <blockquote key={o.volume}>
                  {t('series.overrideIn', { title: titleOf(o.volume) })}: {o.description}
                </blockquote>
              ))}
              <div className="row">
                <button className="small secondary" onClick={() => startEdit(entity)}>
                  {t('common.edit')}
                </button>
                <button className="small danger" onClick={() => void remove(entity)}>
                  {t('common.delete')}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function SeriesPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [addSlug, setAddSlug] = useState('')
  const [nextTitle, setNextTitle] = useState('')
  const [description, setDescription] = useState('')
  const seriesData = useApiData(
    () =>
      seriesApi.get(slug).then((s) => {
        setDescription(s.description)
        return s
      }),
    [slug],
  )
  const series = seriesData.data
  const projectsData = useApiData(() => projectsApi.listProjects(), [slug])
  const projects = projectsData.data ?? []
  const { run, error: actionError } = useAction()
  const error = actionError ?? seriesData.error ?? projectsData.error

  function load() {
    void seriesData.reload()
    void projectsData.reload()
  }

  if (!series) return error ? <ErrorMessage error={error} /> : <Skeleton />

  const candidates = projects.filter(
    (p) =>
      !p.series &&
      !p.translation_of &&
      p.language === series.language &&
      (p.genre === null || p.genre === series.genre),
  )

  async function act(action: () => Promise<unknown>) {
    await run(async () => {
      await action()
      load()
    })
  }

  async function updateVolume(action: () => Promise<SeriesDetail | null>) {
    const updated = await run(action)
    if (updated === undefined) return
    if (updated) seriesData.setData(updated)
    else load()
  }

  return (
    <main>
      <h2 className="project-title">{series.title}</h2>
      <p className="muted">
        {t('series.label')} · {t(`genre.${series.genre}`)} · {t(`bookLanguage.${series.language}`)}
      </p>
      <ErrorMessage error={error} />

      <section className="card">
        <h2>{t('series.volumesHeading')}</h2>
        <p className="muted">{t('series.volumesIntro')}</p>
        {series.volume_info.length === 0 ? (
          <p className="muted">{t('series.noVolumes')}</p>
        ) : (
          <ul className="library-list">
            {series.volume_info.map((volume) => (
              <VolumeRow
                key={volume.slug}
                series={series}
                volume={volume}
                onUpdate={updateVolume}
              />
            ))}
          </ul>
        )}
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault()
            void act(async () => {
              const project = await seriesApi.nextVolume(series.slug, nextTitle.trim())
              navigate(`/projects/${encodeURIComponent(project.slug)}`)
            })
          }}
        >
          <input
            aria-label={t('series.nextVolumeTitle')}
            placeholder={t('series.nextVolumeTitle')}
            value={nextTitle}
            onChange={(e) => setNextTitle(e.target.value)}
            required
          />
          <button type="submit" disabled={!nextTitle.trim()}>
            {series.volumes.length ? t('series.nextVolume') : t('series.firstVolumeNew')}
          </button>
        </form>
        {candidates.length > 0 && (
          <div className="inline-form">
            <select aria-label={t('series.addExisting')} value={addSlug} onChange={(e) => setAddSlug(e.target.value)}>
              <option value="">{t('series.chooseProject')}</option>
              {candidates.map((p) => (
                <option key={p.slug} value={p.slug}>
                  {p.title}
                </option>
              ))}
            </select>
            <button
              className="secondary"
              disabled={!addSlug}
              onClick={() =>
                void act(async () => {
                  await seriesApi.addVolume(series.slug, addSlug)
                  setAddSlug('')
                })
              }
            >
              {t('series.addExisting')}
            </button>
          </div>
        )}
        <SeriesImportForm series={series.slug} onImported={load} />
      </section>

      <SeriesBible series={series} />

      <section className="card stack">
        <h2>{t('series.settingsHeading')}</h2>
        <p className="muted">{t('series.settingsIntro')}</p>
        <label>
          {t('series.description')}
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <div className="row">
          <button onClick={() => void act(() => seriesApi.update(series.slug, { description }))}>
            {t('common.save')}
          </button>
          <button
            className="danger"
            onClick={() => {
              if (!confirm(t('series.confirmDelete', { title: series.title }))) return
              void act(async () => {
                await seriesApi.remove(series.slug)
                navigate('/')
              })
            }}
          >
            {t('series.delete')}
          </button>
        </div>
      </section>
    </main>
  )
}
