import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'

/** "Book is finished": hides "continue writing" and counts the book fully in its series. */
export default function BookFinishedCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const { run, busy, error } = useAction()

  async function toggle(finished: boolean) {
    const updated = await run(() => projectsApi.updateProject(project.slug, { finished }))
    if (updated) onSaved(updated)
  }

  return (
    <section className="card stack">
      <label className="inline">
        <input
          type="checkbox"
          checked={project.finished}
          disabled={busy}
          onChange={(e) => void toggle(e.target.checked)}
        />
        {t('book.finished')}
      </label>
      <p className="hint">{t('book.finishedHint')}</p>
      <ErrorMessage error={error} />
    </section>
  )
}
