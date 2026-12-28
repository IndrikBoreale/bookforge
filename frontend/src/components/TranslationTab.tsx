import { Languages } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { isTranslationRunning, translationApi, type GlossaryEntry } from '../translationApi'
import { useAction } from '../useApi'
import { useJob } from '../useJob'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import type { ProjectTab } from '../projectTab'
import { useFormat } from '../useFormat'
import JobProgress from './ui/JobProgress'
import UntranslatedRules from './UntranslatedRules'
import InfoTip from './ui/InfoTip'

const POLL_MS = 30_000

export default function TranslationTab({ project }: { project: Project }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const slug = project.slug
  const base = `/projects/${encodeURIComponent(slug)}`
  // Poll the status regularly while the batch is running
  const overview = useJob({
    load: () => translationApi.translationOverview(slug),
    deps: [slug],
    isRunning: (o) => isTranslationRunning(o.job),
    ms: POLL_MS,
    tick: async () => {
      const j = await translationApi.pollTranslation(slug)
      overview.setJob((d) => (d ? { ...d, job: j } : d))
    },
  })
  const { job: data, running } = overview
  const { run, busy, busyKey, error: actionError } = useAction({ reload: overview.reload })
  const batchCost = useCostEstimate(slug, 'translation', undefined, (data?.to_translate.length ?? 0) > 0)
  const job = data?.job ?? null
  const failed = job?.status === 'failed'
  const error = [actionError, ...overview.error]

  function patchEntry(entry: GlossaryEntry, changes: Partial<GlossaryEntry>) {
    void run(() => translationApi.updateGlossary(slug, entry.source_id, changes), `entry-${entry.source_id}`)
  }

  if (!data) return <ErrorMessage error={error} />

  const glossary = data.glossary
  const open = glossary.filter((g) => g.status === 'proposed').length
  const approved = data.source_chapters.length - data.to_translate.length

  return (
    <div className="stack">
      <UntranslatedRules overview={data} settings={`${base}/settings`} />
      <section className="card stack">
        <h3>
          1. {t('translation.glossary')} <InfoTip text={t('translation.glossaryTip')} />
        </h3>
        <p className="muted">{t('translation.glossaryIntro')}</p>
        <div className="row">
          <button className="secondary" disabled={busy} onClick={() => void run(() => translationApi.generateGlossary(slug), 'glossary')}>
            {busyKey === 'glossary' ? t('common.working') : glossary.length ? t('translation.regenerateGlossary') : t('translation.generateGlossary')}
          </button>
          {open > 0 && (
            <button disabled={busy} onClick={() => void run(() => translationApi.confirmGlossary(slug), 'confirm')}>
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
                        {t('common.confirm')}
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
        <h3>
          2. {t('translation.translate')} <InfoTip text={t('translation.translateTip')} />
        </h3>
        {(data.to_translate.length > 0 || approved === 0) && (
          <p className="muted">{t('translation.translateIntro', { n: data.to_translate.length })}</p>
        )}
        {approved > 0 && <p className="muted">{t('translation.leftOut', { count: approved })}</p>}
        {batchCost.hint}
        <div className="row">
          <button
            // A failed batch may be there again, with book details that are paid already
            disabled={busy || running || open > 0 || (data.to_translate.length === 0 && !failed)}
            onClick={() => {
              if (batchCost.confirmBudget()) void run(() => translationApi.startTranslation(slug), 'start')
            }}
          >
            {job ? t('translation.startAgain') : t('translation.start')}
          </button>
          {running && (
            <button className="secondary" disabled={busy} onClick={() => void run(() => translationApi.pollTranslation(slug), 'poll')}>
              {t('translation.refresh')}
            </button>
          )}
        </div>
        {open > 0 && <p className="hint">{t('translation.confirmFirst')}</p>}
        {job && (
          <div className="stack">
            <p>
              {t(running ? 'translation.running' : failed ? 'translation.failed' : 'translation.ended')} ·{' '}
              <span className="muted">{fmt.date(job.created_at)}</span>
            </p>
            {job.resumed_at && <p className="hint">{t('translation.resumed')}</p>}
            {failed && <p className="error">{t('translation.failedText')}</p>}
            {running && (
              <JobProgress
                running
                startedAt={job.created_at}
                done={Object.values(job.chapters).filter((s) => s !== 'pending').length}
                total={Object.keys(job.chapters).length}
                unit={t('translation.chaptersUnit')}
                repeating={!!job.counts.repeating}
              />
            )}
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
        <h3>
          3. {t('translation.review')} <InfoTip text={t('translation.reviewTip')} />
        </h3>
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
  descKey: 'tabDesc.translation',
  order: 75,
  area: 'write',
  icon: Languages,
  visible: (project) => Boolean(project.translation_of),
  render: ({ project }) => <TranslationTab project={project} />,
}
