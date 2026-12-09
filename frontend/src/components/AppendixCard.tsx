import { useTranslation } from 'react-i18next'
import {
  APPENDIX_SECTIONS,
  appendixApi,
  type Appendix,
  type AppendixEntry,
  type AppendixSettings,
  type AppendixUpdate,
} from '../appendixApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import '../styles/appendix.css'

/** Appendices of the export: which ones, which entries and their (spoiler-free) texts. */
export default function AppendixCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const data = useApiData(() => appendixApi.get(slug), [slug])
  const action = useAction<'save' | 'generate'>()
  const appendix = data.data

  async function save(update: AppendixUpdate) {
    const updated = await action.run(() => appendixApi.update(slug, update), 'save')
    // After an error the shown state may be ahead of the stored one
    if (updated) data.setData(updated)
    else await data.reload()
  }

  async function generate() {
    if (!confirm(t('appendix.generateConfirm'))) return
    const updated = await action.run(() => appendixApi.generate(slug), 'generate')
    if (updated) data.setData(updated)
  }

  function setting(key: keyof AppendixSettings, value: boolean, current: Appendix) {
    const settings = { ...current.settings, [key]: value }
    // Show the tick at once; the saved answer replaces it
    data.setData({ ...current, settings })
    void save({ settings })
  }

  function saveEntry(entry: AppendixEntry, change: { text?: string | null; include?: boolean }) {
    const text = change.text !== undefined ? change.text : entry.own_text ? entry.text : null
    void save({ entries: [{ entity_id: entry.entity_id, text, include: change.include ?? entry.include }] })
  }

  return (
    <Collapsible id="appendix" title={t('appendix.title')} tip={t('appendix.tip')}>
      <div className="stack appendix-card">
        <p className="muted">{t('appendix.intro')}</p>
        <ErrorMessage error={[action.error, data.error]} />
        {appendix && (
          <>
            <div className="row">
              {APPENDIX_SECTIONS.map((section) => (
                <label key={section} className="inline">
                  <input
                    type="checkbox"
                    checked={appendix.settings[section] ?? false}
                    disabled={action.busy}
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
                    disabled={action.busy}
                    onChange={(e) => setting('previously', e.target.checked, appendix)}
                  />
                  {t('appendix.section.previously')}
                </label>
              )}
            </div>
            <div className="row">
              <button className="secondary" disabled={action.busy} onClick={() => void generate()}>
                {action.busyKey === 'generate' ? t('appendix.generating') : t('appendix.generate')}
              </button>
              <span className="hint">{t('appendix.generateHint')}</span>
            </div>

            {appendix.is_sequel && appendix.settings.previously && (
              <label>
                {t('appendix.section.previously')}
                <textarea
                  key={appendix.previously}
                  rows={8}
                  defaultValue={appendix.previously || appendix.previously_default}
                  onBlur={(e) => {
                    const value = e.target.value.trim()
                    if (value !== (appendix.previously || appendix.previously_default).trim()) {
                      void save({ previously: value })
                    }
                  }}
                />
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
                              onChange={(e) => saveEntry(entry, { include: e.target.checked })}
                            />
                            <strong>{entry.name}</strong>
                          </label>
                          <input
                            key={entry.text}
                            aria-label={t('appendix.text', { name: entry.name })}
                            defaultValue={entry.text}
                            maxLength={2000}
                            disabled={!entry.include}
                            onBlur={(e) => {
                              if (e.target.value.trim() !== entry.text) saveEntry(entry, { text: e.target.value })
                            }}
                          />
                          {entry.own_text ? (
                            <button className="small secondary" onClick={() => saveEntry(entry, { text: null })}>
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
          </>
        )}
      </div>
    </Collapsible>
  )
}
