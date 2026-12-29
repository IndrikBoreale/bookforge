import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  RELATION_KINDS,
  relationsApi,
  type Relation,
  type RelationInput,
  type RelationKind,
  type RelationOverview,
} from '../relationsApi'
import { editsProposal, useCrudList } from '../useCrudList'
import EditableList from './EditableList'
import RelationGraph from './RelationGraph'
import Collapsible from './ui/Collapsible'
import '../styles/relations.css'
import Intro from './ui/Intro'

type Draft = { a: string; b: string; kind: RelationKind; label: string; chapter: string }

const emptyDraft = (): Draft => ({ a: '', b: '', kind: 'friendship', label: '', chapter: '1' })

const toDraft = (r: Relation): Draft => ({
  a: String(r.a_id),
  b: String(r.b_id),
  kind: r.kind,
  label: r.label,
  chapter: String(r.chapter),
})

const toPayload = (d: Draft): RelationInput => ({
  a_id: Number(d.a),
  b_id: Number(d.b),
  kind: d.kind,
  label: d.label.trim(),
  chapter: Number(d.chapter) || 1,
})

function RelationForm({
  data,
  draft,
  onChange,
}: {
  data: RelationOverview
  draft: Draft
  onChange: (patch: Partial<Draft>) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="row">
      {(['a', 'b'] as const).map((side) => (
        <label key={side}>
          {t(`relations.${side}`)}
          <select required value={draft[side]} onChange={(e) => onChange({ [side]: e.target.value })}>
            <option value="">{t('relations.choose')}</option>
            {data.characters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      ))}
      <label>
        {t('relations.kindLabel')}
        <select value={draft.kind} onChange={(e) => onChange({ kind: e.target.value as RelationKind })}>
          {RELATION_KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {t(`relations.kind.${kind}`)}
            </option>
          ))}
        </select>
      </label>
      <label className="grow">
        {t('relations.label')}
        <input
          maxLength={200}
          placeholder={t('relations.labelPlaceholder')}
          value={draft.label}
          onChange={(e) => onChange({ label: e.target.value })}
        />
      </label>
      <label>
        {t('relations.from')}
        <input
          type="number"
          min={1}
          required
          value={draft.chapter}
          onChange={(e) => onChange({ chapter: e.target.value })}
        />
      </label>
    </div>
  )
}

type Props = { slug: string; data: RelationOverview; setData: (data: RelationOverview) => void; reload: () => Promise<unknown> }

/** Relationship graph that can be stepped through chapter by chapter, and the list behind it. */
export default function RelationsCard({ slug, data, setData, reload }: Props) {
  const { t } = useTranslation()
  const last = Math.max(1, ...data.chapters.map((c) => c.number), ...data.relations.map((r) => r.chapter))
  const [chosen, setChosen] = useState<number | null>(null)
  const [focus, setFocus] = useState<number | null>(null)
  const chapter = Math.min(chosen ?? last, last)
  const title = data.chapters.find((c) => c.number === chapter)?.title
  const list = useCrudList<Relation, Draft, RelationInput>({
    create: (input) => relationsApi.create(slug, input),
    update: (id, input) => relationsApi.update(slug, id, input),
    remove: (id) => relationsApi.remove(slug, id),
    emptyDraft,
    toDraft,
    toPayload,
    reload,
  })
  const names = new Map(data.characters.map((c) => [c.id, c.name]))
  const name = (r: Relation) => `${names.get(r.a_id)} – ${names.get(r.b_id)}`
  const proposed = data.relations.filter((r) => r.proposed)
  const confirmed = data.relations.length - proposed.length

  async function suggest() {
    if (editsProposal(data.relations, list) && !confirm(t('leave.replacesProposal'))) return
    const found = await list.run(() => relationsApi.suggest(slug), 'suggest')
    if (found) setData(found)
  }

  async function confirmAll() {
    await list.run(async () => {
      for (const r of proposed) await relationsApi.update(slug, r.id, { proposed: false })
    }, 'confirmAll')
    // Also after an error: some may already be confirmed
    await reload()
  }

  return (
    <Collapsible id="relations" title={t('relations.title')} tip={t('relations.tip')} defaultOpen={data.relations.length > 0} reasons={[!!list.error]}>
      <div className="stack">
        {confirmed === 0 ? (
          <p className="muted">{t('relations.empty')}</p>
        ) : (
          <>
            <div className="row relation-chapter">
              <button
                className="small secondary"
                disabled={chapter <= 1}
                aria-label={t('relations.previous')}
                onClick={() => setChosen(chapter - 1)}
              >
                ‹
              </button>
              <input
                type="range"
                className="grow"
                min={1}
                max={last}
                value={chapter}
                aria-label={t('relations.asOf')}
                aria-valuetext={t('relations.chapter', { n: chapter })}
                onChange={(e) => setChosen(Number(e.target.value))}
              />
              <button
                className="small secondary"
                disabled={chapter >= last}
                aria-label={t('relations.next')}
                onClick={() => setChosen(chapter + 1)}
              >
                ›
              </button>
              <strong>
                {t('relations.chapter', { n: chapter })}
                {title && `: ${title}`}
              </strong>
            </div>
            <RelationGraph data={data} chapter={chapter} focus={focus} onFocus={setFocus} />
            <p className="muted small-text">{t('relations.graphHint')}</p>
          </>
        )}
        <div className="row">
          <button className="secondary" disabled={!!list.busyKey} onClick={() => void suggest()}>
            {list.busyKey === 'suggest' ? t('common.working') : t('relations.suggest')}
          </button>
          {proposed.length > 0 && (
            <button className="secondary" disabled={!!list.busyKey} onClick={() => void confirmAll()}>
              {t('relations.confirmAll', { count: proposed.length })}
            </button>
          )}
        </div>
        <Intro textKey="relations.suggestHint" small />
        {/* New proposals replace the old ones: nothing typed into one meanwhile could stay */}
        <div className="relation-list" inert={list.busyKey === 'suggest'}>
          <EditableList
            items={data.relations}
            list={list}
            name={name}
            head={(r) => <span className="badge">{t(`relations.kind.${r.kind}`)}</span>}
            body={(r) => (
              <p>
                <span className="muted">{t('relations.since', { n: r.chapter })}</span>
                {r.label && ` · ${r.label}`}
              </p>
            )}
            form={(draft, onChange) => <RelationForm data={data} draft={draft} onChange={onChange} />}
            confirm={(r) => list.patch(r, { proposed: false })}
            empty={t('relations.none')}
            addLabel={t('relations.add')}
            deleteKey="relations.confirmDelete"
          />
        </div>
      </div>
    </Collapsible>
  )
}
