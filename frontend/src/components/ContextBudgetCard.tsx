import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

type Budget = Project['context']

/** How much of the earlier book goes into each chapter prompt (rolling recap). */
export default function ContextBudgetCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const { values: budget, dirty, edit, discard, stored } = useEdits<Budget>(project.context)
  const form = useRef<HTMLFormElement>(null)
  const [saved, setSaved] = useState(false)
  const { run, attempt, busy, error } = useAction()

  function change(key: keyof Budget, value: string) {
    edit({ [key]: Number(value) })
    setSaved(false)
  }

  async function store() {
    onSaved(await projectsApi.updateProject(project.slug, { context: budget }))
    stored(budget)
    setSaved(true)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form })

  function save(e: FormEvent) {
    e.preventDefault()
    void run(store)
  }

  return (
    <Collapsible
      id="context-budget"
      title={t('contextBudget.heading')}
      state={t('contextBudget.state', { chapters: project.context.recent_chapters, every: project.context.recap_every })}
      tip={`${t('contextBudget.tip')} ${t('contextBudget.recapEveryHint')}`}
      unsaved={dirty}
      reasons={[!!error]}
    >
      <p className="muted">{t('contextBudget.intro')}</p>
      <form ref={form} className="stack" onSubmit={save}>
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
        <div className="row">
          <button type="submit" disabled={busy}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="good">{t('common.saved')}</span>}
        </div>
        <ErrorMessage error={error} />
      </form>
    </Collapsible>
  )
}
