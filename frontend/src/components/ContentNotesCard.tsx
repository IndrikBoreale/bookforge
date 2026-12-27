import { useTranslation } from 'react-i18next'
import { storedError } from '../api'
import { CONTENT_CATEGORIES, contentNotesApi, type ContentNotes } from '../contentNotesApi'
import { isServerJobRunning } from '../jobsApi'
import { useAction, useApiData } from '../useApi'
import { useJob } from '../useJob'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import JobProgress from './ui/JobProgress'
import '../styles/contentNotes.css'

// The batch is polled every 30 seconds on the server; the page only follows the job
const POLL_MS = 5000

function AgeLine({ notes }: { notes: ContentNotes }) {
  const { t } = useTranslation()
  if (notes.min_age == null) return <p className="muted">{t('contentNotes.notRated')}</p>
  const tooOld = notes.target_age != null && notes.min_age > notes.target_age
  return (
    <>
      <p>
        <strong>{t('contentNotes.minAge', { age: notes.min_age })}</strong>
        {notes.age_reasons.length > 0 && (
          <span className="muted">
            {' '}
            {t('contentNotes.because', {
              reasons: notes.age_reasons.map((c) => t(`contentNotes.category.${c}`)).join(', '),
            })}
          </span>
        )}
      </p>
      {tooOld && <p className="hint warn">{t('contentNotes.aboveTarget', { target: notes.target_age })}</p>}
    </>
  )
}

/** Content notes per chapter and the age recommendation; Claude rates only on request. */
export default function ContentNotesCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const data = useApiData(() => contentNotesApi.get(slug), [slug])
  const save = useAction()
  const job = useJob({
    load: () => contentNotesApi.job(slug),
    deps: [slug],
    isRunning: isServerJobRunning,
    ms: POLL_MS,
    cost: { slug, action: 'content_notes' },
    onFinished: () => void data.reload(),
  })
  const notes = data.data
  const jobError = job.job?.error ? storedError(job.job.error) : null
  const steps = (['batch', 'store'] as const).map((key) => ({ key, label: t(`contentNotes.steps.${key}`) }))

  async function update(change: { export?: boolean; text?: string }) {
    if (!notes) return
    if (change.export !== undefined) data.setData({ ...notes, export: change.export })
    const updated = await save.run(() => contentNotesApi.update(slug, change))
    if (updated) data.setData(updated)
    else await data.reload()
  }

  async function stop() {
    const stopped = await job.run(() => contentNotesApi.cancelJob(slug))
    if (stopped) job.setJob(stopped)
  }

  const rated = notes?.chapters.filter((c) => c.rating) ?? []

  return (
    <Collapsible
      id="content-notes"
      title={t('contentNotes.title')}
      tip={t('contentNotes.tip')}
      actions={
        <button
          className="secondary"
          disabled={job.running || job.busy || !notes?.todo.length}
          onClick={() => void job.start(() => contentNotesApi.startJob(slug), job.setJob)}
        >
          {job.running || job.busy ? t('contentNotes.running') : t('contentNotes.run', { count: notes?.todo.length ?? 0 })}
        </button>
      }
    >
      <div className="stack content-notes">
        <p className="muted">{t('contentNotes.intro')}</p>
        {job.hint}
        {job.job && job.running && (
          <JobProgress
            running
            startedAt={job.job.started_at}
            done={job.job.done}
            total={job.job.total}
            unit={t('contentNotes.unit')}
            steps={steps}
            current={job.job.phase === 'repeat' ? 'batch' : job.job.phase}
            repeating={job.job.phase === 'repeat'}
            onCancel={() => void stop()}
          />
        )}
        <ErrorMessage error={[...job.error, jobError, save.error, data.error]} />
        {notes && (
          <>
            <AgeLine notes={notes} />
            <p className="hint">{t('contentNotes.disclaimer')}</p>
            {rated.length > 0 && (
              <div className="table-wrap">
                <table className="table compact">
                  <thead>
                    <tr>
                      <th>{t('contentNotes.chapter')}</th>
                      {CONTENT_CATEGORIES.map((c) => (
                        <th key={c} title={t(`contentNotes.category.${c}`)}>
                          {t(`contentNotes.short.${c}`)}
                        </th>
                      ))}
                      <th>{t('contentNotes.notes')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rated.map((row) => (
                      <tr key={row.chapter} className={row.stale ? 'stale' : ''}>
                        <td>
                          {row.chapter}
                          {row.stale && <span className="badge warn">{t('contentNotes.stale')}</span>}
                        </td>
                        {CONTENT_CATEGORIES.map((c) => {
                          const level = row.rating?.levels[c] ?? 0
                          return (
                            <td key={c} className={`level-${level}`} title={t(`contentNotes.level.${level}`)}>
                              {level || '·'}
                            </td>
                          )
                        })}
                        <td className="small-text">{row.rating?.notes.join(' · ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <label className="inline">
              <input
                type="checkbox"
                checked={notes.export}
                disabled={save.busy}
                onChange={(e) => void update({ export: e.target.checked })}
              />
              {t('contentNotes.export')}
            </label>
            {notes.export && (
              <label>
                {t('contentNotes.pageText')}
                <textarea
                  key={notes.text}
                  rows={3}
                  defaultValue={notes.text || notes.text_default}
                  placeholder={t('contentNotes.pagePlaceholder')}
                  onBlur={(e) => {
                    const value = e.target.value.trim()
                    if (value !== (notes.text || notes.text_default).trim()) void update({ text: value })
                  }}
                />
              </label>
            )}
          </>
        )}
      </div>
    </Collapsible>
  )
}
