import { BookMarked, BookOpen } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { bibleApi, ENTITY_TYPES, type Entity, type EntityInput, type EntityType } from '../bibleApi'
import { useApiData } from '../useApi'
import { useCrudList } from '../useCrudList'
import { aliasesToText, textToAliases, type EntityDraft } from '../entityDraft'
import { ErrorMessage } from './ErrorMessage'
import EntityFormFields, { EntityHead } from './EntityFormFields'
import type { ProjectTab } from '../projectTab'
import { SeriesBiblePanel } from './SeriesPanels'
import RenameEntityForm from './RenameEntityForm'
import VoiceProfile from './VoiceProfile'

type BibleDraft = EntityDraft & Pick<EntityInput, 'first_chapter' | 'status' | 'always_include'> & { attrText: string }

const emptyDraft = (): BibleDraft => ({
  type: 'character',
  name: '',
  aliasText: '',
  description: '',
  attrText: '',
  first_chapter: null,
  status: 'confirmed',
  always_include: false,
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

const toDraft = (entity: Entity): BibleDraft => ({
  type: entity.type,
  name: entity.name,
  aliasText: aliasesToText(entity.aliases),
  description: entity.description,
  attrText: attributesToText(entity.attributes),
  first_chapter: entity.first_chapter,
  status: entity.status,
  always_include: entity.always_include,
})

const toPayload = ({ aliasText, attrText, ...rest }: BibleDraft): EntityInput => ({
  ...rest,
  aliases: textToAliases(aliasText),
  attributes: textToAttributes(attrText),
})

export default function BibleTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const { data, error: loadError, reload } = useApiData(() => bibleApi.listEntities(slug), [slug])
  const entities = data ?? []
  const [filter, setFilter] = useState<EntityType | 'all'>('all')
  const list = useCrudList<Entity, BibleDraft, EntityInput>({
    create: (payload) => bibleApi.createEntity(slug, payload),
    update: (id, changes) => bibleApi.updateEntity(slug, id, changes),
    remove: (id) => bibleApi.deleteEntity(slug, id),
    emptyDraft,
    toDraft,
    toPayload,
    reload,
  })
  // An entry that was replaced or deleted meanwhile takes its form along
  const forms = list.forms.filter(({ id }) => id === 'new' || entities.some((e) => e.id === id))
  const busy = list.busyKey === 'fromScript'
  const [notice, setNotice] = useState('')
  const [renaming, setRenaming] = useState<number | null>(null)

  async function fromScript() {
    setNotice('')
    await list.run(async () => {
      const result = await bibleApi.bibleFromScript(slug)
      setNotice(
        result.created.length === 0
          ? t('bible.fromScriptNothing')
          : t('bible.fromScriptDone', {
              count: result.created.length,
              skipped: result.skipped.length,
            }),
      )
    }, 'fromScript')
  }

  async function confirmAll(items: Entity[]) {
    const done = await list.run(async () => {
      for (const entity of items) await bibleApi.updateEntity(slug, entity.id, { status: 'confirmed' })
      return true
    })
    // Reload after an error too: some entries may already be confirmed.
    if (!done) await reload()
  }

  const shows = (e: Entity) => filter === 'all' || e.type === filter
  const visible = entities.filter(shows)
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
        <button onClick={() => list.startNew(filter === 'all' ? {} : { type: filter })}>{t('bible.add')}</button>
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
      <ErrorMessage error={[list.error, loadError]} />

      {forms.map((form) => (
        <EntityFormFields
          key={form.id}
          unsaved={list.unsavedForm(form)}
          saving={list.isSaving(form.id)}
          draft={form.draft}
          onChange={(patch) => list.changeForm(form.id, patch)}
          onSave={(e) => void list.saveEdit(e, form)}
          onCancel={() => list.cancelEdit(form.id)}
          extra={
            <>
              <label>
                {t('bible.firstChapter')}
                <input
                  type="number"
                  min={1}
                  value={form.draft.first_chapter ?? ''}
                  onChange={(e) => list.changeForm(form.id, { first_chapter: e.target.value ? Number(e.target.value) : null })}
                />
              </label>
              <label className="inline" title={t('bible.alwaysIncludeHint')}>
                <input
                  type="checkbox"
                  checked={form.draft.always_include ?? false}
                  onChange={(e) => list.changeForm(form.id, { always_include: e.target.checked })}
                />
                {t('bible.alwaysInclude')}
              </label>
            </>
          }
        >
          <label>
            {t('bible.attributes')}
            <textarea
              rows={3}
              placeholder={t('bible.attributesPlaceholder')}
              value={form.draft.attrText}
              onChange={(e) => list.changeForm(form.id, { attrText: e.target.value })}
            />
          </label>
        </EntityFormFields>
      ))}

      {visible.length === 0 && <EmptyState icon={BookMarked} title={t('bible.empty')} />}
      {entities.length > 0 && (
        <ul className="entity-list">
          {/* What the filter hides stays mounted: a voice profile may be open in it */}
          {entities.map((entity) => (
            <li key={entity.id} className={entity.status} hidden={!shows(entity)}>
              <EntityHead entity={entity}>
                {entity.status === 'proposed' && <span className="badge proposed">{t('common.proposed')}</span>}
                {entity.always_include && <span className="badge">{t('bible.alwaysIncluded')}</span>}
              </EntityHead>
              {entity.description && <p>{entity.description}</p>}
              {renaming === entity.id && (
                <RenameEntityForm
                  slug={slug}
                  entity={entity}
                  onCancel={() => setRenaming(null)}
                  onDone={(result) => {
                    setRenaming(null)
                    setNotice(
                      t('search.rename.done', {
                        name: result.entity.name,
                        count: result.replaced,
                        chapters: result.chapters.length,
                        fields: result.book_fields,
                      }),
                    )
                    void reload()
                  }}
                />
              )}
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
                  <button className="small" onClick={() => list.patch(entity, { status: 'confirmed' })}>
                    {t('common.confirm')}
                  </button>
                )}
                <button className="small secondary" onClick={() => list.startEdit(entity)}>
                  {t('common.edit')}
                </button>
                <button className="small secondary" onClick={() => setRenaming(entity.id)}>
                  {t('search.rename.action')}
                </button>
                <button
                  className="small danger"
                  onClick={() => {
                    if (confirm(t('bible.confirmDelete', { name: entity.name }))) void list.remove(entity)
                  }}
                >
                  {t('common.delete')}
                </button>
              </div>
              {entity.type === 'character' && entity.status === 'confirmed' && (
                <VoiceProfile
                  slug={slug}
                  entity={entity}
                  onSave={async (voice) => {
                    await bibleApi.updateEntity(slug, entity.id, { voice })
                    await reload()
                  }}
                />
              )}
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
  descKey: 'tabDesc.bible',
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
