import { ListTree } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, type Outline, type OutlineEntryInput } from '../outlineApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { chapterValue } from './outlineChapters'
import OutlineLengthSummary from './OutlineLengthSummary'
import ScriptGateHint from './ScriptGateHint'
import '../styles/outline.css'

const emptyEntry = (): OutlineEntryInput => ({ source: null, title: '', goal: '', events: '', pov: '', notes: '', target_words: null })

export default function OutlineEditor({
  slug,
  onGenerated,
  limitsVersion,
}: {
  slug: string
  onGenerated: () => Promise<void>
  /** Bumped when the length limits were saved: refresh only the length report, keep unsaved edits. */
  limitsVersion: number
}) {
  const { t } = useTranslation()
  const [entries, setEntries] = useState<OutlineEntryInput[]>([])
  const [target, setTarget] = useState<number | null>(null)
  const [length, setLength] = useState<Outline['length'] | null>(null)
  const [instructions, setInstructions] = useState('')
  const [dirty, setDirty] = useState(false)
  const { run, busy, busyKey, error } = useAction<'save' | 'generate'>()
  const [saved, setSaved] = useState(false)

  const { error: loadError, reload: load } = useApiData(
    () =>
      outlineApi.getOutline(slug).then((o) => {
        setEntries(
          // `source` keeps the loaded chapter number so saving moves threads and setups along.
          o.entries.map(({ number, title, goal, events, pov, notes, target_words }) => ({
            source: number,
            title,
            goal,
            events,
            pov,
            notes,
            target_words,
          })),
        )
        setLength(o.length)
        setTarget(o.target_chapters)
        setDirty(false)
      }),
    [slug],
  )

  useEffect(() => {
    if (limitsVersion === 0) return
    let current = true
    outlineApi.getOutline(slug).then(
      (o) => current && setLength(o.length),
      () => {}, // the report stays as it was; saving the outline refreshes it
    )
    return () => {
      current = false
    }
  }, [slug, limitsVersion])

  function change(index: number, patch: Partial<OutlineEntryInput>) {
    setEntries(entries.map((e, i) => (i === index ? { ...e, ...patch } : e)))
    setDirty(true)
    setSaved(false)
  }

  function move(index: number, delta: number) {
    const next = [...entries]
    const [item] = next.splice(index, 1)
    next.splice(index + delta, 0, item)
    setEntries(next)
    setDirty(true)
  }

  function remove(index: number) {
    setEntries(entries.filter((_, i) => i !== index))
    setDirty(true)
  }

  function insert(index: number) {
    const next = [...entries]
    next.splice(index, 0, emptyEntry())
    setEntries(next)
    setDirty(true)
  }

  async function save() {
    await run(async () => {
      await outlineApi.saveOutline(slug, entries, target)
      await load()
      setSaved(true)
    }, 'save')
  }

  async function generate() {
    if (entries.length > 0 && !confirm(t('outline.confirmGenerate'))) return
    await run(async () => {
      await outlineApi.generateOutline(slug, target, instructions)
      await load()
      await onGenerated()
    }, 'generate')
  }

  return (
    <section className="card">
      <h3>{t('outline.heading')}</h3>
      <p className="muted">{t('outline.intro')}</p>
      <ScriptGateHint slug={slug} />
      <div className="stack">
        <div className="row">
          <label>
            {t('outline.targetChapters')}
            <input
              type="number"
              min={1}
              max={200}
              placeholder={t('outline.targetAuto')}
              value={target ?? ''}
              onChange={(e) => {
                setTarget(chapterValue(e.target.value))
                setDirty(true)
              }}
            />
          </label>
          <label className="grow">
            {t('outline.instructions')}
            <input
              value={instructions}
              placeholder={t('outline.instructionsPlaceholder')}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </label>
          <button disabled={busy} onClick={() => void generate()}>
            {busyKey === 'generate' ? t('outline.generating') : t('outline.generate')}
          </button>
        </div>
        <ErrorMessage error={[error, loadError]} />
        {length && entries.length > 0 && <OutlineLengthSummary length={length} dirty={dirty} />}
        {entries.length === 0 && <EmptyState icon={ListTree} title={t('outline.empty')} />}
        <ol className="outline-list">
          {entries.map((entry, i) => (
            <li key={i} className="card">
              <div className="row spread">
                <strong>{t('chapters.label', { number: i + 1 })}</strong>
                <div className="row">
                  <button className="small secondary" disabled={i === 0} onClick={() => move(i, -1)} aria-label={t('outline.up')}>
                    ↑
                  </button>
                  <button
                    className="small secondary"
                    disabled={i === entries.length - 1}
                    onClick={() => move(i, 1)}
                    aria-label={t('outline.down')}
                  >
                    ↓
                  </button>
                  <button className="small secondary" onClick={() => insert(i + 1)}>
                    {t('outline.insertAfter')}
                  </button>
                  <button className="small danger" onClick={() => remove(i)}>
                    {t('common.delete')}
                  </button>
                </div>
              </div>
              <div className="row">
                <label className="grow">
                  {t('outline.title')}
                  <input value={entry.title} onChange={(e) => change(i, { title: e.target.value })} />
                </label>
                <label>
                  {t('outline.pov')}
                  <input value={entry.pov} onChange={(e) => change(i, { pov: e.target.value })} />
                </label>
                <label>
                  {t('outline.targetWords')}
                  <input
                    type="number"
                    min={100}
                    max={50000}
                    step={50}
                    placeholder={t('outline.targetAuto')}
                    value={entry.target_words ?? ''}
                    onChange={(e) => change(i, { target_words: e.target.value === '' ? null : Number(e.target.value) })}
                  />
                </label>
              </div>
              <label>
                {t('outline.goal')}
                <textarea rows={2} value={entry.goal} onChange={(e) => change(i, { goal: e.target.value })} />
              </label>
              <label>
                {t('outline.events')}
                <textarea rows={3} value={entry.events} onChange={(e) => change(i, { events: e.target.value })} />
              </label>
              <label>
                {t('outline.notes')}
                <textarea rows={1} value={entry.notes} onChange={(e) => change(i, { notes: e.target.value })} />
              </label>
            </li>
          ))}
        </ol>
        <div className="row">
          <button className="secondary" onClick={() => insert(entries.length)}>
            {t('outline.add')}
          </button>
          <button disabled={busy || !dirty} onClick={() => void save()}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="good">{t('outline.saved')}</span>}
        </div>
      </div>
    </section>
  )
}
