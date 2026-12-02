import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError, GENRES, type BookLanguage, type Genre } from '../api'
import { learningApi, type RuleStatus } from '../learningApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { useErrorText } from '../components/useErrorText'
import { useAction, useApiData } from '../useApi'

const GROUPS: RuleStatus[] = ['proposed', 'active', 'rejected']

function sourceLink(source: string) {
  const [project, chapter] = source.split('#')
  return chapter ? `/projects/${encodeURIComponent(project)}/chapters/${chapter}` : null
}

export default function LearningPage() {
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const [language, setLanguage] = useState<BookLanguage>('de')
  const rulesData = useApiData(() => learningApi.listRules(language), [language])
  const runsData = useApiData(() => learningApi.learningRuns(), [language])
  const rules = rulesData.data ?? []
  const runs = runsData.data ?? []
  const [newRule, setNewRule] = useState('')
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null)
  const { run: runAction, error: actionError } = useAction()
  const error = actionError ?? rulesData.error ?? runsData.error

  async function act(action: () => Promise<unknown>) {
    const done = await runAction(async () => {
      await action()
      return true
    })
    if (done) {
      void rulesData.reload()
      void runsData.reload()
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault()
    if (!newRule.trim()) return
    await act(() => learningApi.createRule({ language, text: newRule.trim() }))
    setNewRule('')
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  return (
    <main className="stack">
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
            value={newRule}
            onChange={(e) => setNewRule(e.target.value)}
            placeholder={t('learning.newRulePlaceholder')}
            aria-label={t('learning.newRule')}
          />
          <button type="submit" disabled={!newRule.trim()}>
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
                {items.map((r) => (
                  <li key={r.id} className={`rule rule-${r.status}`}>
                    {editing?.id === r.id ? (
                      <div className="row">
                        <input
                          className="grow"
                          value={editing.text}
                          onChange={(e) => setEditing({ id: r.id, text: e.target.value })}
                          aria-label={t('learning.ruleText')}
                        />
                        <button
                          className="small"
                          onClick={() =>
                            void act(async () => {
                              await learningApi.updateRule(r.id, { text: editing.text })
                              setEditing(null)
                            })
                          }
                        >
                          {t('common.save')}
                        </button>
                        <button className="small secondary" onClick={() => setEditing(null)}>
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
                          {GENRES.map((g) => (
                            <option key={g} value={g}>
                              {t(`genre.${g}`)}
                            </option>
                          ))}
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
                      <button className="small secondary" onClick={() => setEditing({ id: r.id, text: r.text })}>
                        {t('common.edit')}
                      </button>
                      <button
                        className="small danger"
                        onClick={() => {
                          if (confirm(t('learning.confirmDelete'))) void act(() => learningApi.deleteRule(r.id))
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
          <h3>{t('learning.runs')}</h3>
          <table className="table">
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td className="muted">{dateFmt.format(new Date(run.created_at))}</td>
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
