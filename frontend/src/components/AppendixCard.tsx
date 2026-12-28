import { useTranslation } from 'react-i18next'
import {
  APPENDIX_SECTIONS,
  appendixApi,
  type Appendix,
  type AppendixSettings,
} from '../appendixApi'
import { useApiData } from '../useApi'
import { useSavedOnBlur } from '../useSavedOnBlur'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import '../styles/appendix.css'

/** A change beside the texts: ticks, or an entry that is left out, taken in or gets its Bible text back. */
type Change = { settings: AppendixSettings } | { entity_id: number; include?: boolean; reset?: boolean }

/** The texts by entry ID, and "Previously". */
const textsOf = (appendix: Appendix | null): Record<string, string> => ({
  previously: appendix?.previously || appendix?.previously_default || '',
  ...Object.fromEntries((appendix?.entries ?? []).map((entry) => [entry.entity_id, entry.text])),
})

/** Appendices of the export: which ones, which entries and their (spoiler-free) texts. */
export default function AppendixCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const data = useApiData(() => appendixApi.get(slug), [slug])
  const appendix = data.data

  const form = useSavedOnBlur<Record<string, string>, Appendix, Change>({ data: appendix, textsOf, store, onStored: data.setData })

  function store(now: Appendix | null, { previously, ...texts }: Partial<Record<string, string>>, change?: Change) {
    if (change && 'settings' in change) return appendixApi.update(slug, change)
    if (previously !== undefined) return appendixApi.update(slug, { previously })
    const id = change?.entity_id ?? Number(Object.keys(texts)[0])
    const entry = now?.entries.find((e) => e.entity_id === id)
    // Without a new text the stored one stays: an own one, or the Bible text (null)
    const text = texts[id] ?? (entry?.own_text && !change?.reset ? entry.text : null)
    return appendixApi.update(slug, { entries: [{ entity_id: id, text, include: change?.include ?? entry?.include ?? true }] })
  }

  // After an error the shown state may be ahead of the stored one; typed texts stay
  const save = (...args: Parameters<typeof form.save>) => void form.save(...args).catch(() => data.reload())

  function generate() {
    if (confirm(t('appendix.generateConfirm'))) form.replace(() => appendixApi.generate(slug))
  }

  function setting(key: keyof AppendixSettings, value: boolean, current: Appendix) {
    const settings = { ...current.settings, [key]: value }
    // Show the tick at once; the saved answer replaces it
    data.setData({ ...current, settings })
    save({ settings })
  }

  return (
    <Collapsible id="appendix" title={t('appendix.title')} tip={t('appendix.tip')} unsaved={form.dirty} reasons={[!!form.error]}>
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
              <button className="secondary" disabled={form.busy} onClick={generate}>
                {form.replacing ? t('appendix.generating') : t('appendix.generate')}
              </button>
              <span className="hint">{t('appendix.generateHint')}</span>
            </div>

            {/* Claude replaces the texts: nothing may be typed until the answer is there */}
            <div className="stack appendix-texts" inert={form.replacing}>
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
                                onChange={(e) => save({ entity_id: entry.entity_id, include: e.target.checked })}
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
                              <button className="small secondary" onClick={() => save({ entity_id: entry.entity_id, reset: true }, String(entry.entity_id))}>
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
