import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'

type Budget = Project['context']

/** How much of the earlier book goes into each chapter prompt (rolling recap). */
export default function ContextBudgetCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const [budget, setBudget] = useState<Budget>(project.context)
  const [saved, setSaved] = useState(false)
  const { run, busy, error } = useAction()

  function change(key: keyof Budget, value: string) {
    setBudget({ ...budget, [key]: Number(value) })
    setSaved(false)
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    const updated = await run(() => projectsApi.updateProject(project.slug, { context: budget }))
    if (!updated) return
    onSaved(updated)
    setSaved(true)
  }

  return (
    <section className="card">
      <h3>{t('contextBudget.heading')}</h3>
      <p className="muted">{t('contextBudget.intro')}</p>
      <form className="stack" onSubmit={save}>
        <div className="row">
          <label>
            {t('contextBudget.recentChapters')}
            <input
              type="number"
              min={1}
              max={50}
              value={budget.recent_chapters}
              onChange={(e) => change('recent_chapters', e.target.value)}
            />
          </label>
          <label>
            {t('contextBudget.recapEvery')}
            <input
              type="number"
              min={1}
              max={50}
              value={budget.recap_every}
              onChange={(e) => change('recap_every', e.target.value)}
            />
          </label>
        </div>
        <p className="hint">{t('contextBudget.recapEveryHint')}</p>
        <div className="row">
          <button type="submit" disabled={busy}>
            {t('common.save')}
          </button>
          {saved && <span className="good">{t('common.saved')}</span>}
        </div>
        <ErrorMessage error={error} />
      </form>
    </section>
  )
}
