import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import GenreOptions from '../components/GenreOptions'
import { Link } from 'react-router-dom'
import { ApiError, type BookLanguage, type Genre } from '../api'
import { learningApi, type RuleStatus } from '../learningApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { useErrorText } from '../components/useErrorText'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useFormat } from '../useFormat'
import { useOpenForms, type OpenForm } from '../useOpenForms'
import { useUnsavedInput, type UnsavedInput } from '../useUnsavedInput'
import type { Page } from '../page'
import { GraduationCap } from 'lucide-react'
import InfoTip from '../components/ui/InfoTip'

const GROUPS: RuleStatus[] = ['proposed', 'active', 'rejected']

function sourceLink(source: string) {
  const [project, chapter] = source.split('#')
  return chapter ? `/projects/${encodeURIComponent(project)}/chapters/${chapter}` : null
}

export const page: Page = { path: '/learning', labelKey: 'nav.learning', descKey: 'navDesc.learning', icon: GraduationCap, navOrder: 30 }

/** Registers the text of a rule, also while the page shows the other language. */
function UnsavedRule(input: UnsavedInput) {
  useUnsavedInput(input)
  return null
}

export default function LearningPage() {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const [language, setLanguage] = useState<BookLanguage>('de')
  const rulesData = useApiData(() => learningApi.listRules(language), [language])
  const runsData = useApiData(() => learningApi.learningRuns(), [language])
  const rules = rulesData.data ?? []
  const runs = runsData.data ?? []
  const newRule = useEdits({ text: '' }, ({ text }) => text.trim())
  // With their saved text: the forms come back when the author returns to the rules' language
  const editing = useOpenForms<number, { text: string }>()
  const { run: act, attempt, busy, error: actionError } = useAction({
    reload: () => Promise.all([rulesData.reload(), runsData.reload()]),
  })
  const error = [actionError, rulesData.error, runsData.error]

  async function storeNew() {
    await attempt(() => learningApi.createRule({ language, text: newRule.values.text.trim() }))
    newRule.stored(newRule.values)
  }

  async function storeRule(form: OpenForm<number, { text: string }>) {
    await attempt(() => learningApi.updateRule(form.id, form.draft))
    editing.close(form.id)
  }

  useUnsavedInput({ dirty: newRule.dirty, busy, onSave: storeNew, onDiscard: newRule.discard })

  function add(e: FormEvent) {
    e.preventDefault()
    if (newRule.dirty) storeNew().catch(() => {}) // `error` shows it
  }

  return (
    <main className="stack">
      {editing.forms.map((form) => (
        <UnsavedRule key={form.id} dirty={editing.changed(form)} busy={busy} onSave={() => storeRule(form)} onDiscard={() => editing.close(form.id)} />
      ))}
      <h2 className="project-title">{t('learning.heading')}</h2>
      <section className="card stack">
        <p className="muted">{t('learning.intro')}</p>
        <p className="muted">{t('learning.genreIntro')}</p>
        <div className="row">
          <label>
            {t('learning.language')}
            <select value={language} onChange={(e) => setLanguage(e.target.value as BookLanguage)}>
              <option value="de">{t('bookLanguage.de')}</option>
              <option value="en">{t('bookLanguage.en')}</option>
            </select>
          </label>
        </div>
        <form className="inline-form" onSubmit={add}>
          <input
            value={newRule.values.text}
            onChange={(e) => newRule.edit({ text: e.target.value })}
            placeholder={t('learning.newRulePlaceholder')}
            aria-label={t('learning.newRule')}
          />
          <button type="submit" disabled={busy || !newRule.dirty}>
            {t('learning.addRule')}
          </button>
        </form>
        <ErrorMessage error={error} />
      </section>

      {GROUPS.map((group) => {
        const items = rules.filter((r) => r.status === group)
        if (group !== 'active' && items.length === 0) return null
        return (
          <section key={group} className="card stack">
            <h3>
              {t(`learning.group.${group}`)} ({items.length})
            </h3>
            {group === 'proposed' && <p className="muted">{t('learning.proposedIntro')}</p>}
            {items.length === 0 ? (
              <p className="muted">{t('learning.noActive')}</p>
            ) : (
              <ul className="rule-list">
                {items.map((r) => ({ r, form: editing.forms.find((f) => f.id === r.id) })).map(({ r, form }) => (
                  <li key={r.id} className={`rule rule-${r.status}`}>
                    {form ? (
                      // It closes once it is saved: what is typed meanwhile would go with it
                      <div className="row" inert={busy}>
                        <input
                          className="grow"
                          value={form.draft.text}
                          onChange={(e) => editing.change(r.id, { text: e.target.value })}
                          aria-label={t('learning.ruleText')}
                        />
                        <button
                          className="small"
                          onClick={() => storeRule(form).catch(() => {})}
                        >
                          {t('common.save')}
                        </button>
                        <button className="small secondary" onClick={() => editing.close(r.id)}>
                          {t('common.cancel')}
                        </button>
                      </div>
                    ) : (
                      <strong>{r.text}</strong>
                    )}
                    <span className="muted small-text">
                      {t('learning.evidence', { count: r.evidence_count })}
                      {r.sources.length > 0 && ' · '}
                      {r.sources.map((s, i) => {
                        const link = sourceLink(s)
                        return (
                          <span key={s}>
                            {i > 0 && ', '}
                            {link ? <Link to={link}>{s.replace('#', ' · ')}</Link> : t('learning.manual')}
                          </span>
                        )
                      })}
                    </span>
                    {r.examples.length > 0 && (
                      <ul className="examples">
                        {r.examples.map((ex, i) => (
                          <li key={i}>
                            <span className="before">{ex.before}</span> → <span className="after">{ex.after}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    <div className="row">
                      <label className="inline">
                        {t('learning.genre')}
                        <select
                          value={r.genre ?? 'general'}
                          onChange={(e) =>
                            void act(() => learningApi.updateRule(r.id, { genre: e.target.value as Genre | 'general' }))
                          }
                        >
                          <option value="general">{t('genre.general')}</option>
                          <GenreOptions />
                        </select>
                      </label>
                      {r.status !== 'active' && (
                        <button className="small" onClick={() => void act(() => learningApi.updateRule(r.id, { status: 'active' }))}>
                          {t('learning.activate')}
                        </button>
                      )}
                      {r.status !== 'rejected' && (
                        <button className="small secondary" onClick={() => void act(() => learningApi.updateRule(r.id, { status: 'rejected' }))}>
                          {t('learning.reject')}
                        </button>
                      )}
                      <button className="small secondary" onClick={() => editing.open(r.id, { text: r.text })}>
                        {t('common.edit')}
                      </button>
                      <button
                        className="small danger"
                        onClick={() => {
                          if (!confirm(t('learning.confirmDelete'))) return
                          void act(async () => {
                            await learningApi.deleteRule(r.id)
                            editing.close(r.id)
                          })
                        }}
                      >
                        {t('common.delete')}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )
      })}

      {runs.length > 0 && (
        <section className="card stack">
          <h3>
            {t('learning.runs')} <InfoTip text={t('learning.tip')} />
          </h3>
          <table className="table">
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td className="muted">{fmt.date(run.created_at)}</td>
                  <td>
                    <Link to={`/projects/${encodeURIComponent(run.project)}/chapters/${run.chapter}`}>
                      {run.project} · {t('chapters.label', { number: run.chapter })}
                    </Link>
                  </td>
                  <td>
                    {run.status === 'done'
                      ? t('learning.runDone', { changes: run.changes, created: run.new_rules, updated: run.updated_rules })
                      : run.status === 'skipped'
                        ? t('learning.runSkipped')
                        : errorText(new ApiError(run.error ?? 'unknown'))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  )
}
