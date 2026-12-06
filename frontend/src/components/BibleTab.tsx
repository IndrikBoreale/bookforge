import { BookMarked, BookOpen } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { bibleApi, ENTITY_TYPES, type Entity, type EntityInput, type EntityType } from '../bibleApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import type { ProjectTab } from '../projectTab'
import { SeriesBiblePanel } from './SeriesPanels'

const emptyDraft = (type: EntityType = 'character'): EntityInput => ({
  type,
  name: '',
  aliases: [],
  description: '',
  attributes: {},
  first_chapter: null,
  status: 'confirmed',
})

function attributesToText(attrs: Record<string, string>) {
  return Object.entries(attrs)
    .map(([k, v]) => `${k}: ${v}`)
    .join('\n')
}

function textToAttributes(text: string) {
  const result: Record<string, string> = {}
  for (const line of text.split('\n')) {
    const idx = line.indexOf(':')
    if (idx <= 0) continue
    const key = line.slice(0, idx).trim()
    const value = line.slice(idx + 1).trim()
    if (key) result[key] = value
  }
  return result
}

export default function BibleTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const { data, error: loadError, reload } = useApiData(() => bibleApi.listEntities(slug), [slug])
  const entities = data ?? []
  const [filter, setFilter] = useState<EntityType | 'all'>('all')
  const [editingId, setEditingId] = useState<number | 'new' | null>(null)
  const [draft, setDraft] = useState<EntityInput>(emptyDraft())
  const [aliasText, setAliasText] = useState('')
  const [attrText, setAttrText] = useState('')
  const { run, busyKey, error, clearError } = useAction<'fromScript'>()
  const busy = busyKey === 'fromScript'
  const [notice, setNotice] = useState('')

  function startNew() {
    const d = emptyDraft(filter === 'all' ? 'character' : filter)
    setDraft(d)
    setAliasText('')
    setAttrText('')
    setEditingId('new')
    clearError()
  }

  function startEdit(entity: Entity) {
    setDraft({ ...entity })
    setAliasText(entity.aliases.join(', '))
    setAttrText(attributesToText(entity.attributes))
    setEditingId(entity.id)
    clearError()
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    const payload: EntityInput = {
      ...draft,
      aliases: aliasText
        .split(',')
        .map((a) => a.trim())
        .filter(Boolean),
      attributes: textToAttributes(attrText),
    }
    await run(async () => {
      if (editingId === 'new') await bibleApi.createEntity(slug, payload)
      else if (editingId !== null) await bibleApi.updateEntity(slug, editingId, payload)
      setEditingId(null)
      await reload()
    })
  }

  async function confirmEntity(entity: Entity) {
    await run(async () => {
      await bibleApi.updateEntity(slug, entity.id, { status: 'confirmed' })
      await reload()
    })
  }

  async function remove(entity: Entity) {
    if (!confirm(t('bible.confirmDelete', { name: entity.name }))) return
    await run(async () => {
      await bibleApi.deleteEntity(slug, entity.id)
      if (editingId === entity.id) setEditingId(null)
      await reload()
    })
  }

  async function fromScript() {
    setNotice('')
    await run(async () => {
      const result = await bibleApi.bibleFromScript(slug)
      setNotice(
        result.created.length === 0
          ? t('bible.fromScriptNothing')
          : t('bible.fromScriptDone', {
              count: result.created.length,
              skipped: result.skipped.length,
            }),
      )
      await reload()
    }, 'fromScript')
  }

  async function confirmAll(items: Entity[]) {
    await run(async () => {
      for (const entity of items) await bibleApi.updateEntity(slug, entity.id, { status: 'confirmed' })
    })
    // Reload even after an error: some entries may already be confirmed.
    await reload()
  }

  const visible = entities.filter((e) => filter === 'all' || e.type === filter)
  const proposed = visible.filter((e) => e.status === 'proposed')

  return (
    <section className="card">
      <p className="muted">{t('bible.intro')}</p>
      <div className="row">
        <select
          aria-label={t('bible.filter')}
          value={filter}
          onChange={(e) => setFilter(e.target.value as EntityType | 'all')}
        >
          <option value="all">{t('bible.allTypes')}</option>
          {ENTITY_TYPES.map((type) => (
            <option key={type} value={type}>
              {t(`entityType.${type}`)}
            </option>
          ))}
        </select>
        <button onClick={startNew}>{t('bible.add')}</button>
        <button className="secondary" disabled={busy} onClick={() => void fromScript()}>
          {busy ? t('bible.fromScriptBusy') : t('bible.fromScript')}
        </button>
        {proposed.length > 0 && (
          <button className="secondary" disabled={busy} onClick={() => void confirmAll(proposed)}>
            {t('bible.confirmAll', { count: proposed.length })}
          </button>
        )}
      </div>
      <p className="muted small-text">{t('bible.fromScriptHint')}</p>
      {notice && <p className="hint">{notice}</p>}
      <ErrorMessage error={[error, loadError]} />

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
              <input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                required
              />
            </label>
            <label>
              {t('bible.firstChapter')}
              <input
                type="number"
                min={1}
                value={draft.first_chapter ?? ''}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    first_chapter: e.target.value ? Number(e.target.value) : null,
                  })
                }
              />
            </label>
          </div>
          <label>
            {t('bible.aliases')}
            <input
              placeholder={t('bible.aliasesPlaceholder')}
              value={aliasText}
              onChange={(e) => setAliasText(e.target.value)}
            />
          </label>
          <label>
            {t('bible.description')}
            <textarea
              rows={3}
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            />
          </label>
          <label>
            {t('bible.attributes')}
            <textarea
              rows={3}
              placeholder={t('bible.attributesPlaceholder')}
              value={attrText}
              onChange={(e) => setAttrText(e.target.value)}
            />
          </label>
          <div className="row">
            <button type="submit">{t('common.save')}</button>
            <button type="button" className="secondary" onClick={() => {
                setEditingId(null)
                clearError()
              }}>
              {t('common.cancel')}
            </button>
          </div>
        </form>
      )}

      {visible.length === 0 ? (
        <EmptyState icon={BookMarked} title={t('bible.empty')} />
      ) : (
        <ul className="entity-list">
          {visible.map((entity) => (
            <li key={entity.id} className={entity.status}>
              <div className="entity-head">
                <span className="badge">{t(`entityType.${entity.type}`)}</span>
                <strong>{entity.name}</strong>
                {entity.aliases.length > 0 && (
                  <span className="muted">({entity.aliases.join(', ')})</span>
                )}
                {entity.status === 'proposed' && (
                  <span className="badge proposed">{t('common.proposed')}</span>
                )}
              </div>
              {entity.description && <p>{entity.description}</p>}
              {Object.keys(entity.attributes).length > 0 && (
                <p className="small-text">
                  {Object.entries(entity.attributes).map(([key, value], i) => (
                    <span key={key}>
                      {i > 0 && ' · '}
                      <span className="muted">{key}:</span> {value}
                    </span>
                  ))}
                </p>
              )}
              <div className="row">
                {entity.status === 'proposed' && (
                  <button className="small" onClick={() => void confirmEntity(entity)}>
                    {t('common.confirm')}
                  </button>
                )}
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

export const tab: ProjectTab = {
  path: 'bible',
  labelKey: 'tabs.bible',
  order: 40,
  group: 'write',
  icon: BookOpen,
  render: ({ project, slug }) => (
    <>
      <BibleTab slug={slug} />
      <SeriesBiblePanel project={project} />
    </>
  ),
}
