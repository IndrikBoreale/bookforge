import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { saveBlob } from '../api'
import { audiobookApi, type Pronunciation, type ScriptFormat } from '../audiobookApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useFormat } from '../useFormat'
import { useKeptAction } from '../useKeptAction'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

const FIELDS = ['term', 'spoken', 'ipa'] as const
type Draft = { lexicon: Pronunciation[]; narrator: string }

// A row that was added and left empty is nothing to save
const toSave = ({ lexicon, narrator }: Draft): Draft => ({
  lexicon: lexicon.filter((entry) => FIELDS.some((field) => entry[field].trim())),
  narrator,
})

/** Audiobook preparation: how names are spoken, and the recording script per chapter. */
export default function AudiobookCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data, setData, error: loadError } = useApiData(() => audiobookApi.get(slug), [slug])
  const action = useAction<'save' | 'suggest'>()
  const exporting = useKeptAction<ScriptFormat>(`audiobook/${slug}`)
  const { attempt, busyKey } = action
  const busy = action.busy || exporting.busy
  const error = action.error ?? exporting.error
  const {
    values: draft,
    dirty,
    edit: change,
    discard,
    stored,
  } = useEdits<Draft>({ lexicon: data?.lexicon ?? [], narrator: data?.narrator ?? '' }, toSave)
  const form = useRef<HTMLFormElement>(null)
  const [notice, setNotice] = useState('')

  function edit(patch: Partial<Draft>) {
    change(patch)
    setNotice('')
  }

  function run<T>(work: () => Promise<T>, key: 'save' | 'suggest') {
    exporting.clearError()
    return action.run(work, key)
  }

  const editEntry = (i: number, patch: Partial<Pronunciation>) =>
    edit({ lexicon: draft.lexicon.map((entry, j) => (j === i ? { ...entry, ...patch } : entry)) })

  async function store() {
    setData(await audiobookApi.save(slug, toSave(draft)))
    stored(draft)
  }

  useUnsavedInput({ dirty, busy: action.busy, onSave: () => attempt(store, 'save'), onDiscard: discard, form })

  function save(e: FormEvent) {
    e.preventDefault()
    void run(store, 'save')
  }

  async function suggest() {
    const found = await run(() => audiobookApi.suggest(slug), 'suggest')
    if (!found) return
    const known = new Set(draft.lexicon.map((entry) => entry.term))
    const added = found.filter((entry) => !known.has(entry.term))
    if (added.length) edit({ lexicon: [...draft.lexicon, ...added] })
    setNotice(added.length ? t('audiobook.suggested', { count: added.length }) : t('audiobook.suggestedNone'))
  }

  async function exportScript(format: ScriptFormat) {
    // The export reads what is stored: unsaved edits go first
    if (dirty && !form.current?.reportValidity()) return
    if (dirty && !(await run(() => store().then(() => true), 'save'))) return
    action.clearError()
    await exporting.run(async () => {
      const { blob, filename } = await audiobookApi.exportScript(slug, format)
      saveBlob(blob, filename)
    }, format)
  }

  return (
    <Collapsible id="audiobook" title={t('audiobook.title')} tip={t('audiobook.tip')} unsaved={dirty} reasons={[!!error]}>
      <div className="stack audiobook">
        <p className="muted">{t('audiobook.intro')}</p>
        <ErrorMessage error={[error, loadError]} />
        {data && (
          // Claude's suggestions are added to the list as it is now: no input meanwhile
          <form ref={form} className="stack" onSubmit={save} inert={busyKey === 'suggest'}>
            <p>
              {data.chapters === 0
                ? t('audiobook.noChapters')
                : t('audiobook.length', {
                    count: data.chapters,
                    words: fmt.number(data.words),
                    hours: Math.floor(data.minutes / 60),
                    minutes: data.minutes % 60,
                  })}
            </p>
            <h4>{t('audiobook.lexicon')}</h4>
            {draft.lexicon.length === 0 ? (
              <p className="muted">{t('audiobook.empty')}</p>
            ) : (
              <div className="table-wrap">
                <table className="table compact">
                  <thead>
                    <tr>
                      {FIELDS.map((field) => (
                        <th key={field}>{t(`audiobook.${field}`)}</th>
                      ))}
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {draft.lexicon.map((entry, i) => (
                      <tr key={i}>
                        {FIELDS.map((field) => (
                          <td key={field}>
                            <input
                              aria-label={t('audiobook.fieldOf', {
                                field: t(`audiobook.${field}`),
                                term: entry.term || i + 1,
                              })}
                              maxLength={field === 'term' ? 80 : 120}
                              // Without the word the rest of the row could not be stored
                              {...(field === 'term' && (entry.spoken.trim() || entry.ipa.trim()) ? { required: true, pattern: '.*\\S.*' } : {})}
                              value={entry[field]}
                              onChange={(e) => editEntry(i, { [field]: e.target.value })}
                            />
                          </td>
                        ))}
                        <td>
                          <button
                            type="button"
                            className="small danger"
                            aria-label={t('audiobook.remove', { term: entry.term || i + 1 })}
                            onClick={() => edit({ lexicon: draft.lexicon.filter((_, j) => j !== i) })}
                          >
                            {t('common.delete')}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="row">
              <button
                type="button"
                className="small secondary"
                onClick={() => edit({ lexicon: [...draft.lexicon, { term: '', spoken: '', ipa: '' }] })}
              >
                {t('audiobook.add')}
              </button>
              <button type="button" className="small secondary" disabled={busy} onClick={() => void suggest()}>
                {busyKey === 'suggest' ? t('common.working') : t('audiobook.suggest')}
              </button>
              <span className="muted small-text">{t('audiobook.suggestHint')}</span>
            </div>
            {notice && <p className="hint">{notice}</p>}
            <label>
              {t('audiobook.narrator')}
              <input maxLength={200} value={draft.narrator} onChange={(e) => edit({ narrator: e.target.value })} />
            </label>
            <div className="row">
              <button type="submit" disabled={busy || !dirty}>
                {t('common.save')}
              </button>
              {dirty && <span className="hint warn">{t('audiobook.unsaved')}</span>}
            </div>
            <div className="row">
              {(['ssml', 'text'] as const).map((format) => (
                <button
                  key={format}
                  type="button"
                  className="secondary"
                  disabled={busy || data.chapters === 0}
                  onClick={() => void exportScript(format)}
                >
                  {t(`audiobook.export.${format}`)}
                </button>
              ))}
            </div>
            <p className="muted small-text">{t('audiobook.exportHint')}</p>
          </form>
        )}
      </div>
    </Collapsible>
  )
}
