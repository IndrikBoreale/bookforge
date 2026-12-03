import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ENTITY_TYPES, type EntityType } from '../bibleApi'
import { ErrorMessage } from './ErrorMessage'
import { useAction, useApiData } from '../useApi'
import { seriesApi, type SeriesDetail, type SeriesEntity, type SeriesEntityInput } from '../seriesApi'

const emptyEntity = (): SeriesEntityInput => ({
  type: 'character',
  name: '',
  aliases: [],
  description: '',
  first_volume: 1,
})

export default function SeriesBible({ series }: { series: SeriesDetail }) {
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
