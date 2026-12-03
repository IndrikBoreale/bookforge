import { Languages } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { translationApi, type GlossaryEntry } from '../translationApi'
import { useAction, useApiData } from '../useApi'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import type { ProjectTab } from '../projectTab'

const POLL_MS = 30_000

export default function TranslationTab({ project }: { project: Project }) {
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const slug = project.slug
  const base = `/projects/${encodeURIComponent(slug)}`
  const { data, setData, error: loadError, reload } = useApiData(() => translationApi.translationOverview(slug), [slug])
  const { run: act, busy, busyKey, error: actionError } = useAction()
  const { run: poll, error: pollError } = useAction()
  const error = actionError ?? pollError ?? loadError
  const batchCost = useCostEstimate(slug, 'translation', undefined, (data?.source_chapters.length ?? 0) > 0)

  const job = data?.job ?? null
  const running = job?.status === 'in_progress'

  // Poll the status regularly while the batch is running
  useEffect(() => {
    if (!running) return
    const timer = setInterval(async () => {
      const j = await poll(() => translationApi.pollTranslation(slug))
      if (j !== undefined) setData((d) => (d ? { ...d, job: j } : d))
    }, POLL_MS)
    return () => clearInterval(timer)
  }, [running, slug, poll, setData])

  async function run(label: string, action: () => Promise<unknown>) {
    await act(async () => {
      await action()
      await reload()
    }, label)
  }

  function patchEntry(entry: GlossaryEntry, changes: Partial<GlossaryEntry>) {
    void run(`entry-${entry.source_id}`, () => translationApi.updateGlossary(slug, entry.source_id, changes))
  }

  if (!data) return <ErrorMessage error={error} />

  const glossary = data.glossary
  const open = glossary.filter((g) => g.status === 'proposed').length
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  return (
    <div className="stack">
      <section className="card stack">
        <h3>1. {t('translation.glossary')}</h3>
        <p className="muted">{t('translation.glossaryIntro')}</p>
        <div className="row">
          <button className="secondary" disabled={busy} onClick={() => void run('glossary', () => translationApi.generateGlossary(slug))}>
            {busyKey === 'glossary' ? t('chapter.working') : glossary.length ? t('translation.regenerateGlossary') : t('translation.generateGlossary')}
          </button>
          {open > 0 && (
            <button disabled={busy} onClick={() => void run('confirm', () => translationApi.confirmGlossary(slug))}>
              {t('translation.confirmAll', { n: open })}
            </button>
          )}
        </div>
        {glossary.length > 0 && (
          <table className="table glossary">
            <thead>
              <tr>
                <th>{t('translation.german')}</th>
                <th>{t('translation.english')}</th>
                <th>{t('translation.keep')}</th>
                <th>{t('translation.status')}</th>
              </tr>
            </thead>
            <tbody>
              {glossary.map((g) => (
                <tr key={g.source_id} className={g.status}>
                  <td>
                    <span className="badge">{t(`entityType.${g.type}`)}</span> {g.source_name}
                    {g.reason && <div className="muted small-text">{g.reason}</div>}
                  </td>
                  <td>
                    <input
                      key={g.name}
                      defaultValue={g.name}
                      disabled={g.keep}
                      aria-label={t('translation.english')}
                      onBlur={(e) => {
                        const name = e.target.value.trim()
                        if (name && name !== g.name) patchEntry(g, { name })
                      }}
                    />
                  </td>
                  <td>
                    <input type="checkbox" checked={g.keep} onChange={(e) => patchEntry(g, { keep: e.target.checked })} />
                  </td>
                  <td>
                    {g.status === 'confirmed' ? (
                      <span className="badge chapter-approved">{t('translation.confirmed')}</span>
                    ) : (
                      <button className="small" onClick={() => patchEntry(g, { status: 'confirmed' })}>
                        {t('bible.confirm')}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card stack">
        <h3>2. {t('translation.translate')}</h3>
        <p className="muted">{t('translation.translateIntro', { n: data.source_chapters.length })}</p>
        {batchCost.hint}
        <div className="row">
          <button
            disabled={busy || running || open > 0 || data.source_chapters.length === 0}
            onClick={() => {
              if (batchCost.confirmBudget()) void run('start', () => translationApi.startTranslation(slug))
            }}
          >
            {job ? t('translation.startAgain') : t('translation.start')}
          </button>
          {running && (
            <button className="secondary" disabled={busy} onClick={() => void run('poll', () => translationApi.pollTranslation(slug))}>
              {t('translation.refresh')}
            </button>
          )}
        </div>
        {open > 0 && <p className="hint">{t('translation.confirmFirst')}</p>}
        {job && (
          <div className="stack">
            <p>
              {running ? t('translation.running') : t('translation.ended')} ·{' '}
              <span className="muted">{dateFmt.format(new Date(job.created_at))}</span>
            </p>
            <ul className="chapter-list">
              {Object.entries(job.chapters).map(([n, state]) => (
                <li key={n}>
                  <Link to={`${base}/chapters/${n}`}>{t('chapters.label', { number: n })}</Link>
                  <span className={`badge translation-${state}`}>{t(`translationState.${state}`)}</span>
                  {job.errors[n] && <span className="error">{errorText(new ApiError(job.errors[n]))}</span>}
                </li>
              ))}
            </ul>
            {job.errors.book && <p className="error">{t('translation.bookFailed')}</p>}
          </div>
        )}
      </section>

      <section className="card stack">
        <h3>3. {t('translation.review')}</h3>
        <p className="muted">{t('translation.reviewIntro')}</p>
        <div className="row">
          <Link to={`${base}/chapters`}>{t('translation.toChapters')}</Link>
          <Link to={`/projects/${encodeURIComponent(data.source)}`}>{t('translation.toSource', { title: data.source_title })}</Link>
        </div>
      </section>
      <ErrorMessage error={error} />
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'translation',
  labelKey: 'tabs.translation',
  order: 60,
  group: 'review',
  icon: Languages,
  visible: (project) => Boolean(project.translation_of),
  render: ({ project }) => <TranslationTab project={project} />,
}
