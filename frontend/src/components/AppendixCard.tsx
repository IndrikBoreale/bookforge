import { useTranslation } from 'react-i18next'
import {
  APPENDIX_SECTIONS,
  appendixApi,
  type Appendix,
  type AppendixEntry,
  type AppendixSettings,
  type AppendixUpdate,
} from '../appendixApi'
import { useApiData } from '../useApi'
import { useSavedOnBlur } from '../useSavedOnBlur'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import '../styles/appendix.css'

type EntryUpdate = NonNullable<AppendixUpdate['entries']>[number]
/** A change beside the texts: a tick, or an entry with the text it is to have from now on. */
type Change = { settings?: AppendixSettings; entry?: EntryUpdate }

/** Appendices of the export: which ones, which entries and their (spoiler-free) texts. */
export default function AppendixCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const data = useApiData(() => appendixApi.get(slug), [slug])
  const appendix = data.data

  // The texts by entry ID, and "Previously"
  const saved: Record<string, string> = { previously: appendix?.previously || appendix?.previously_default || '' }
  for (const entry of appendix?.entries ?? []) saved[entry.entity_id] = entry.text
  const form = useSavedOnBlur<Record<string, string>, Change>(saved, store)

  async function store({ previously, ...texts }: Partial<Record<string, string>>, { settings, entry }: Change = {}) {
    const entries: EntryUpdate[] = Object.entries(texts)
      .map(([id, text]) => ({ entity_id: Number(id), text, include: isIncluded(Number(id)) }))
      .filter(({ entity_id }) => entity_id !== entry?.entity_id)
    if (entry) entries.push(entry)
    data.setData(await appendixApi.update(slug, { settings, entries, previously }))
  }

  const isIncluded = (id: number) => appendix?.entries.find((e) => e.entity_id === id)?.include ?? true

  // After an error the shown state may be ahead of the stored one; typed texts stay
  const save = (change: Change) => void form.save(change).catch(() => data.reload())

  async function generate() {
    if (!confirm(t('appendix.generateConfirm'))) return
    // Claude replaces what is stored, never a text that is not
    if (form.dirty && !(await form.save().then(() => true, () => false))) return
    const updated = await form.run(() => appendixApi.generate(slug), 'generate')
    if (updated) data.setData(updated)
  }

  function setting(key: keyof AppendixSettings, value: boolean, current: Appendix) {
    const settings = { ...current.settings, [key]: value }
    // Show the tick at once; the saved answer replaces it
    data.setData({ ...current, settings })
    save({ settings })
  }

  function setIncluded({ entity_id, own_text, text }: AppendixEntry, include: boolean) {
    // Without a typed text the stored one stays: an own one, or the Bible text (null)
    const typed = form.field(String(entity_id)).value
    save({ entry: { entity_id, include, text: typed.trim() !== text ? typed : own_text ? text : null } })
  }

  return (
    <Collapsible id="appendix" title={t('appendix.title')} tip={t('appendix.tip')}>
      <div className="stack appendix-card">
        <p className="muted">{t('appendix.intro')}</p>
        <ErrorMessage error={[form.error, data.error]} />
        {appendix && (
          <>
            <div className="row">
              {APPENDIX_SECTIONS.map((section) => (
                <label key={section} className="inline">
                  <input
                    type="checkbox"
                    checked={appendix.settings[section] ?? false}
                    disabled={form.busy}
                    onChange={(e) => setting(section, e.target.checked, appendix)}
                  />
                  {t(`appendix.section.${section}`)}
                </label>
              ))}
              {appendix.is_sequel && (
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={appendix.settings.previously ?? false}
                    disabled={form.busy}
                    onChange={(e) => setting('previously', e.target.checked, appendix)}
                  />
                  {t('appendix.section.previously')}
                </label>
              )}
            </div>
            <div className="row">
              <button className="secondary" disabled={form.busy} onClick={() => void generate()}>
                {form.busyKey === 'generate' ? t('appendix.generating') : t('appendix.generate')}
              </button>
              <span className="hint">{t('appendix.generateHint')}</span>
            </div>

            {/* Claude replaces the texts: nothing may be typed until the answer is there */}
            <div className="stack appendix-texts" inert={form.busyKey === 'generate'}>
              {appendix.is_sequel && appendix.settings.previously && (
                <label>
                  {t('appendix.section.previously')}
                  <textarea rows={8} {...form.field('previously')} />
                </label>
              )}

              {appendix.entries.length === 0 ? (
                <p className="muted">{t('appendix.empty')}</p>
              ) : (
                APPENDIX_SECTIONS.filter((s) => appendix.settings[s]).map((section) => {
                  const entries = appendix.entries.filter((e) => e.section === section)
                  if (entries.length === 0) return null
                  return (
                    <div key={section} className="stack">
                      <h4>{t(`appendix.section.${section}`)}</h4>
                      <ul className="appendix-entries">
                        {entries.map((entry) => (
                          <li key={entry.entity_id} className={entry.include ? '' : 'excluded'}>
                            <label className="inline">
                              <input
                                type="checkbox"
                                checked={entry.include}
                                aria-label={t('appendix.include', { name: entry.name })}
                                onChange={(e) => setIncluded(entry, e.target.checked)}
                              />
                              <strong>{entry.name}</strong>
                            </label>
                            <input
                              aria-label={t('appendix.text', { name: entry.name })}
                              {...form.field(String(entry.entity_id))}
                              maxLength={2000}
                              disabled={!entry.include}
                            />
                            {entry.own_text ? (
                              <button className="small secondary" onClick={() => save({ entry: { entity_id: entry.entity_id, include: entry.include, text: null } })}>
                                {t('appendix.reset')}
                              </button>
                            ) : (
                              <span className="badge">{t('appendix.fromBible')}</span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )
                })
              )}
            </div>
          </>
        )}
      </div>
    </Collapsible>
  )
}
