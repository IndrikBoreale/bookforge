import { ListTree, Lock, LockOpen } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, type Outline, type OutlineEntryInput } from '../outlineApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import { chapterValue } from './outlineChapters'
import type { ReplaceProposals } from './StoryMatrixRegenerate'
import OutlineLengthSummary from './OutlineLengthSummary'
import ScriptGateHint from './ScriptGateHint'
import '../styles/outline.css'
import Intro from './ui/Intro'

type Draft = { entries: OutlineEntryInput[]; target: number | null }

const toDraft = (o: Outline | null): Draft => ({
  // `source` keeps the loaded chapter number so saving moves threads and setups along.
  entries: (o?.entries ?? []).map(({ number, title, goal, events, pov, notes, target_words, pinned }) => ({
    source: number,
    title,
    goal,
    events,
    pov,
    notes,
    target_words,
    pinned,
  })),
  target: o?.target_chapters ?? null,
})

const emptyEntry = (): OutlineEntryInput => ({ source: null, title: '', goal: '', events: '', pov: '', notes: '', target_words: null, pinned: false })

export default function OutlineEditor({
  slug,
  shared,
  proposals,
  limitsVersion,
  onOutline,
}: {
  slug: string
  /** The first entries a plot variant shares with its original: shown, not editable. */
  shared: number
  /** A new outline comes with new threads and setups. */
  proposals: ReplaceProposals
  /** Bumped when the length limits were saved: reload the length report, keep unsaved edits. */
  limitsVersion: number
  /** Reports the stored outline and whether there are unsaved edits. */
  onOutline: (state: { saved: Outline | null; dirty: boolean }) => void
}) {
  const { t } = useTranslation()
  const [instructions, setInstructions] = useState('')
  const { run, attempt, busy, busyKey, error } = useAction<'save' | 'generate'>()
  const [saved, setSaved] = useState(false)
  // Saved limits reload the outline for its length report; unsaved edits stay.
  const outline = useApiData(() => outlineApi.getOutline(slug), [slug, limitsVersion])
  const { values, dirty, edit, discard } = useEdits(toDraft(outline.data))
  const { entries, target } = values
  useEffect(() => onOutline({ saved: outline.data, dirty }), [onOutline, outline.data, dirty])
  // Without the loaded outline a save would store an empty one
  const locked = busy || !outline.data
  const length = outline.data?.length ?? null
  // Approved chapters and those shared with the original stay anyway; the number is the place in the list
  const fixed = (index: number) => index < shared || (outline.data?.fixed ?? []).includes(index + 1)
  const pinnable = entries.filter((_, i) => !fixed(i))
  const allPinned = pinnable.every((e) => e.pinned)
  const kept = entries.filter((e, i) => e.pinned || fixed(i)).length

  // A saved or generated outline replaces the loaded one and any load still in flight.
  function show(o: Outline) {
    outline.setData(o)
    discard()
  }

  function change(index: number, patch: Partial<OutlineEntryInput>) {
    edit({ entries: entries.map((e, i) => (i === index ? { ...e, ...patch } : e)) })
    setSaved(false)
  }

  function pinAll(pinned: boolean) {
    edit({ entries: entries.map((e, i) => (fixed(i) ? e : { ...e, pinned })) })
    setSaved(false)
  }

  function move(index: number, delta: number) {
    const next = [...entries]
    const [item] = next.splice(index, 1)
    next.splice(index + delta, 0, item)
    edit({ entries: next })
  }

  function remove(index: number) {
    edit({ entries: entries.filter((_, i) => i !== index) })
  }

  function insert(index: number) {
    const next = [...entries]
    next.splice(index, 0, emptyEntry())
    edit({ entries: next })
  }

  async function store() {
    show(await outlineApi.saveOutline(slug, entries, target))
    setSaved(true)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store, 'save'), onDiscard: discard })

  async function generate() {
    const replaced = kept > 0 ? t('outline.confirmGenerateKept', { kept, total: entries.length }) : t('outline.confirmGenerate')
    const question = [entries.length > 0 && replaced, proposals.warning].filter(Boolean).join('\n\n')
    if (question && !confirm(question)) return
    await run(async () => {
      // Claude plans from the saved outline: what was typed or pinned last counts too
      if (dirty) await store()
      await proposals.replace(async () => show(await outlineApi.generateOutline(slug, target, instructions)))
    }, 'generate')
  }

  return (
    <section className="card">
      <h3>{t('outline.heading')}</h3>
      <Intro textKey="outline.intro" />
      <ScriptGateHint slug={slug} />
      <div className="stack">
        <div className="row">
          <label>
            {t('outline.targetChapters')}
            <input
              type="number"
              min={1}
              max={200}
              disabled={locked}
              placeholder={t('outline.targetAuto')}
              value={target ?? ''}
              onChange={(e) => edit({ target: chapterValue(e.target.value) })}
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
          <button disabled={locked} onClick={() => void generate()}>
            {busyKey === 'generate' ? t('outline.generating') : t('outline.generate')}
          </button>
        </div>
        <ErrorMessage error={[error, outline.error]} />
        {length && entries.length > 0 && <OutlineLengthSummary length={length} dirty={dirty} />}
        {entries.length === 0 && <EmptyState icon={ListTree} title={t('outline.empty')} />}
        {pinnable.length > 0 && (
          <div className="row">
            <button className="small secondary" disabled={busy} onClick={() => pinAll(!allPinned)}>
              {allPinned ? <LockOpen size={14} aria-hidden /> : <Lock size={14} aria-hidden />} {allPinned ? t('outline.unpinAll') : t('outline.pinAll')}
            </button>
            <span className="muted">{t('outline.pinHint')}</span>
          </div>
        )}
        {/* A save or a new outline replaces the entries: nothing typed meanwhile could stay */}
        <ol className="outline-list" inert={busy}>
          {entries.map((entry, i) => (
            <li key={i} className={`card${entry.pinned || fixed(i) ? ' pinned' : ''}`}>
              <div className="row spread">
                <strong>{t('chapters.label', { number: i + 1 })}</strong>
                <div className="row">
                  <button
                    className="small secondary pin"
                    disabled={fixed(i)}
                    aria-pressed={entry.pinned || fixed(i)}
                    title={fixed(i) ? t('outline.pinnedAnyway') : t('outline.pinTip')}
                    onClick={() => change(i, { pinned: !entry.pinned })}
                  >
                    {entry.pinned || fixed(i) ? <Lock size={14} aria-hidden /> : <LockOpen size={14} aria-hidden />}{' '}
                    {entry.pinned || fixed(i) ? t('outline.pinned') : t('outline.pin')}
                  </button>
                  <button className="small secondary" disabled={i === 0 || i <= shared} onClick={() => move(i, -1)} aria-label={t('outline.up')}>
                    ↑
                  </button>
                  <button
                    className="small secondary"
                    disabled={i === entries.length - 1 || i < shared}
                    onClick={() => move(i, 1)}
                    aria-label={t('outline.down')}
                  >
                    ↓
                  </button>
                  <button className="small secondary" disabled={i < shared - 1} onClick={() => insert(i + 1)}>
                    {t('outline.insertAfter')}
                  </button>
                  <button className="small danger" disabled={i < shared} onClick={() => remove(i)}>
                    {t('common.delete')}
                  </button>
                </div>
              </div>
              <div className="row">
                <label className="grow">
                  {t('outline.title')}
                  <input disabled={i < shared} value={entry.title} onChange={(e) => change(i, { title: e.target.value })} />
                </label>
                <label>
                  {t('outline.pov')}
                  <input disabled={i < shared} value={entry.pov} onChange={(e) => change(i, { pov: e.target.value })} />
                </label>
                <label>
                  {t('outline.targetWords')}
                  <input
                    type="number"
                    disabled={i < shared}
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
                <textarea disabled={i < shared} rows={2} value={entry.goal} onChange={(e) => change(i, { goal: e.target.value })} />
              </label>
              <label>
                {t('outline.events')}
                <textarea disabled={i < shared} rows={3} value={entry.events} onChange={(e) => change(i, { events: e.target.value })} />
              </label>
              <label>
                {t('outline.notes')}
                <textarea disabled={i < shared} rows={1} value={entry.notes} onChange={(e) => change(i, { notes: e.target.value })} />
              </label>
            </li>
          ))}
        </ol>
        <div className="row">
          <button className="secondary" disabled={locked} onClick={() => insert(entries.length)}>
            {t('outline.add')}
          </button>
          <button disabled={locked || !dirty} onClick={() => void run(store, 'save')}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="good">{t('outline.saved')}</span>}
        </div>
      </div>
    </section>
  )
}
