import { useTranslation } from 'react-i18next'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import EntityFormFields, { EntityHead } from './EntityFormFields'
import { useApiData } from '../useApi'
import { useCrudList } from '../useCrudList'
import { aliasesToText, textToAliases, type EntityDraft } from '../entityDraft'
import { seriesApi, type SeriesDetail, type SeriesEntity, type SeriesEntityInput } from '../seriesApi'

type SeriesDraft = EntityDraft & { first_volume: number; always_include: boolean }

const emptyDraft = (): SeriesDraft => ({
  type: 'character',
  name: '',
  aliasText: '',
  description: '',
  first_volume: 1,
  always_include: false,
})

const toDraft = (entity: SeriesEntity): SeriesDraft => ({
  type: entity.type,
  name: entity.name,
  aliasText: aliasesToText(entity.aliases),
  description: entity.description,
  first_volume: entity.first_volume,
  always_include: entity.always_include,
})

const toPayload = ({ aliasText, ...rest }: SeriesDraft): SeriesEntityInput => ({
  ...rest,
  aliases: textToAliases(aliasText),
})

export default function SeriesBible({ series }: { series: SeriesDetail }) {
  const { t } = useTranslation()
  // The numbers of the entries follow the order of the volumes
  const { data, error: loadError, reload } = useApiData(() => seriesApi.bible(series.slug), [series.slug, series.volumes.join()])
  const entities = data ?? []
  const list = useCrudList<SeriesEntity, SeriesDraft, SeriesEntityInput>({
    create: (payload) => seriesApi.createEntity(series.slug, payload),
    update: (id, changes) => seriesApi.updateEntity(series.slug, id, changes),
    remove: (id) => seriesApi.deleteEntity(series.slug, id),
    emptyDraft,
    toDraft,
    toPayload,
    reload,
  })
  // An entry that was replaced or deleted meanwhile takes its form along
  const forms = list.forms.filter(({ id }) => id === 'new' || entities.some((e) => e.id === id))

  const titleOf = (slug: string) =>
    series.volume_info.find((v) => v.slug === slug)?.title ?? slug

  return (
    <Collapsible
      id="series-bible"
      title={t('series.bibleHeading')}
      state={data && t('series.bibleState', { count: data.length })}
      reasons={[!!list.error, !!loadError]}
    >
      <p className="muted">{t('series.bibleIntro')}</p>
      <div className="row">
        <button className="secondary" onClick={() => list.startNew()}>
          {t('bible.add')}
        </button>
      </div>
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
                {t('series.firstVolume')}
                <input
                  type="number"
                  min={1}
                  value={form.draft.first_volume}
                  onChange={(e) => list.changeForm(form.id, { first_volume: Number(e.target.value) || 1 })}
                />
              </label>
              <label className="inline" title={t('bible.alwaysIncludeHint')}>
                <input
                  type="checkbox"
                  checked={form.draft.always_include}
                  onChange={(e) => list.changeForm(form.id, { always_include: e.target.checked })}
                />
                {t('bible.alwaysInclude')}
              </label>
            </>
          }
        />
      ))}
      {entities.length === 0 ? (
        <p className="muted">{t('bible.empty')}</p>
      ) : (
        <ul className="entity-list">
          {entities.map((entity) => (
            <li key={entity.id}>
              <EntityHead entity={entity}>
                <span className="badge">{t('series.fromVolume', { number: entity.first_volume })}</span>
                {entity.always_include && <span className="badge">{t('bible.alwaysIncluded')}</span>}
              </EntityHead>
              {entity.description && <p>{entity.description}</p>}
              {entity.overrides.map((o) => (
                <blockquote key={o.volume}>
                  {t('series.overrideIn', { title: titleOf(o.volume) })}: {o.description}
                </blockquote>
              ))}
              <div className="row">
                <button className="small secondary" onClick={() => list.startEdit(entity)}>
                  {t('common.edit')}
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
            </li>
          ))}
        </ul>
      )}
    </Collapsible>
  )
}
