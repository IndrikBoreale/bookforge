import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { saveBlob } from '../api'
import { audiobookApi, type Pronunciation, type ScriptFormat } from '../audiobookApi'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

const FIELDS = ['term', 'spoken', 'ipa'] as const

/** Audiobook preparation: how names are spoken, and the recording script per chapter. */
export default function AudiobookCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data, setData, error: loadError } = useApiData(() => audiobookApi.get(slug), [slug])
  const { run, busy, busyKey, error } = useAction<'save' | 'suggest' | ScriptFormat>()
  // Unsaved edits; null shows the saved lexicon
  const [edited, setEdited] = useState<{ lexicon: Pronunciation[]; narrator: string } | null>(null)
  const [notice, setNotice] = useState('')
  const draft = edited ?? data
  const dirty = edited !== null

  function edit(change: Partial<{ lexicon: Pronunciation[]; narrator: string }>) {
    if (draft) setEdited({ lexicon: draft.lexicon, narrator: draft.narrator, ...change })
    setNotice('')
  }

  const editEntry = (i: number, change: Partial<Pronunciation>) =>
    draft && edit({ lexicon: draft.lexicon.map((entry, j) => (j === i ? { ...entry, ...change } : entry)) })

  /** Saves unsaved edits, so an export never misses them; false if that failed. */
  async function save(): Promise<boolean> {
    if (!edited) return true
    const lexicon = edited.lexicon.filter((entry) => entry.term.trim())
    const saved = await run(() => audiobookApi.save(slug, { ...edited, lexicon }), 'save')
    if (!saved) return false
    setData(saved)
    setEdited(null)
    return true
  }

  async function suggest() {
    const found = await run(() => audiobookApi.suggest(slug), 'suggest')
    if (!found || !draft) return
    const known = new Set(draft.lexicon.map((entry) => entry.term))
    const added = found.filter((entry) => !known.has(entry.term))
    if (added.length) edit({ lexicon: [...draft.lexicon, ...added] })
    setNotice(added.length ? t('audiobook.suggested', { count: added.length }) : t('audiobook.suggestedNone'))
  }

  async function exportScript(format: ScriptFormat) {
    if (!(await save())) return
    await run(async () => {
      const { blob, filename } = await audiobookApi.exportScript(slug, format)
      saveBlob(blob, filename)
    }, format)
  }

  return (
    <Collapsible id="audiobook" title={t('audiobook.title')} tip={t('audiobook.tip')}>
      <div className="stack audiobook">
        <p className="muted">{t('audiobook.intro')}</p>
        <ErrorMessage error={[error, loadError]} />
        {data && draft && (
          <>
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
                              value={entry[field]}
                              onChange={(e) => editEntry(i, { [field]: e.target.value })}
                            />
                          </td>
                        ))}
                        <td>
                          <button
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
                className="small secondary"
                onClick={() => edit({ lexicon: [...draft.lexicon, { term: '', spoken: '', ipa: '' }] })}
              >
                {t('audiobook.add')}
              </button>
              <button className="small secondary" disabled={busy} onClick={() => void suggest()}>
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
              <button disabled={busy || !dirty} onClick={() => void save()}>
                {t('common.save')}
              </button>
              {dirty && <span className="hint">{t('audiobook.unsaved')}</span>}
            </div>
            <div className="row">
              {(['ssml', 'text'] as const).map((format) => (
                <button
                  key={format}
                  className="secondary"
                  disabled={busy || data.chapters === 0}
                  onClick={() => void exportScript(format)}
                >
                  {t(`audiobook.export.${format}`)}
                </button>
              ))}
            </div>
            <p className="muted small-text">{t('audiobook.exportHint')}</p>
          </>
        )}
      </div>
    </Collapsible>
  )
}
