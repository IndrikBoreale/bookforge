import { NotebookPen, Plus } from 'lucide-react'
import { Fragment, useState, type FormEvent } from 'react'
import { flushSync } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { chaptersApi, type ChapterStatus } from '../chaptersApi'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useJob } from '../useJob'
import { isServerJobRunning } from '../jobsApi'
import JobProgress from './ui/JobProgress'
import ActivityFeed from './ActivityFeed'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'
import EmptyState from './ui/EmptyState'
import type { ProjectTab } from '../projectTab'
import { useFormat } from '../useFormat'
import '../styles/activity.css'
import InfoTip from './ui/InfoTip'
import { useAnchor } from '../useAnchor'
import { useUnsavedInput } from '../useUnsavedInput'

const REQUIREMENTS = ['script', 'outline', 'bible', 'timeline'] as const
const POLL_MS = 3000
// Status pipeline in order; the progress bar fills one step per status.
const STATUS_STEPS: ChapterStatus[] = ['planned', 'plan_approved', 'review_pending', 'auto_checked', 'approved']

export default function ChaptersTab({ project }: { project: Project }) {
  const slug = project.slug
  const isTranslation = !!project.translation_of
  const { t } = useTranslation()
  const newChapterAnchor = useAnchor('new-chapter')
  const fmt = useFormat()
  const navigate = useNavigate()
  const {
    data,
    error: loadError,
    reload,
  } = useApiData(
    () =>
      Promise.all([
        chaptersApi.listChapters(slug),
        chaptersApi.listIssues(slug, 'open'),
        isTranslation ? Promise.resolve(null) : chaptersApi.planningStatus(slug),
      ]),
    [slug, isTranslation],
  )
  const [chapters, issues, planning] = data ?? [[], [], null]
  const { values, dirty, edit, discard, stored } = useEdits({ title: '', brief: '' }, (v) => [v.title.trim(), v.brief.trim()])
  const { run, attempt, busy: creating, error: createError } = useAction()
  // Planning errors (plan from outline and scene plans) share one slot
  const plan = useAction()
  const { run: runPlan, busy: planBusy, error } = plan
  const [notice, setNotice] = useState<string | null>(null)
  // M27: scene plans run as a background job on the server; poll it while it runs
  const plansJob = useJob({
    load: () => (isTranslation ? Promise.resolve(null) : chaptersApi.scenePlansJob(slug)),
    deps: [slug, isTranslation],
    isRunning: isServerJobRunning,
    ms: POLL_MS,
    onFinished: () => void reload(),
    action: plan,
  })
  const { job, running: beatsBusy, pollError } = plansJob

  const totalWords = chapters.reduce((sum, c) => sum + c.word_count, 0)
  const withoutBeats = chapters.filter((c) => c.status === 'planned' && !c.beats.trim())
  const chapterUrl = (n: number) => `/projects/${encodeURIComponent(slug)}/chapters/${n}`

  async function store() {
    const chapter = await chaptersApi.createChapter(slug, { title: values.title.trim(), brief: values.brief })
    // At once: opening the new chapter must not ask about what is stored by now
    flushSync(() => stored(values))
    void reload()
    return chapter
  }

  useUnsavedInput({ dirty, busy: creating, onSave: () => attempt(store), onDiscard: discard })

  async function create(e: FormEvent) {
    e.preventDefault()
    const chapter = await run(store)
    if (chapter) navigate(chapterUrl(chapter.number))
  }

  const busy = planBusy || beatsBusy

  async function planFromOutline() {
    setNotice(null)
    await runPlan(async () => {
      await chaptersApi.planChapters(slug)
      await reload()
    })
  }

  /** Scene plans one chapter after another on the server; the author sees progress and can stop. */
  async function generateBeats() {
    setNotice(null)
    await plansJob.start(() => chaptersApi.startScenePlans(slug), plansJob.setJob)
  }

  async function stopBeats() {
    const stopped = await runPlan(() => chaptersApi.cancelScenePlans(slug))
    if (stopped) plansJob.setJob(stopped)
  }

  return (
    <section className="card">
      <p className="muted">{isTranslation ? t('translation.chaptersIntro') : t('chapters.intro')}</p>
      {!isTranslation && <ScriptGateHint slug={slug} />}

      {!isTranslation && planning && (
        <div className="stack planning">
          <h3>
            {t('planning.heading')} <InfoTip text={t('planning.tip')} />
          </h3>
          <p className="muted">{t('planning.intro')}</p>
          <ul className="requirements">
            {REQUIREMENTS.map((key) => {
              const ok = !planning.missing.includes(key)
              const n = {
                script: 0,
                outline: planning.outline_entries,
                bible: planning.bible_entries,
                timeline: planning.timeline_entries,
              }[key]
              return (
                <li key={key} className={ok ? 'ok' : 'missing'}>
                  <span aria-hidden="true">{ok ? '✓' : '✗'}</span> {t(`planning.req.${key}`, { n })}
                </li>
              )
            })}
          </ul>
          {planning.outline_entries > 0 && (
            <p className="muted">
              {planning.unplanned.length > 0
                ? t('planning.unplanned', { count: planning.unplanned.length })
                : t('planning.allPlanned')}
            </p>
          )}
          {job && beatsBusy ? (
            <JobProgress
              running
              startedAt={job.started_at}
              done={job.done}
              total={job.total}
              unit={t('planning.unit')}
              detail={job.phase && <span className="hint">{t('planning.current', { number: job.phase })}</span>}
              onCancel={() => void stopBeats()}
              cancelLabel={t('planning.stop')}
            />
          ) : (
            <div className="row">
              <button disabled={busy || !planning.ready || planning.unplanned.length === 0} onClick={() => void planFromOutline()}>
                {planBusy ? t('common.working') : t('planning.create')}
              </button>
              {withoutBeats.length > 0 && (
                <button className="secondary" disabled={busy} onClick={() => void generateBeats()}>
                  {t('planning.beats', { count: withoutBeats.length })}
                </button>
              )}
            </div>
          )}
          {notice && <p className="hint">{notice}</p>}
          {job && !beatsBusy && job.status === 'done' && <p className="hint">{t('planning.done')}</p>}
          {job?.status === 'interrupted' && <p className="hint">{t('planning.interrupted')}</p>}
          {job?.error && <ErrorMessage error={new ApiError(job.error.code as string, (job.error.params ?? {}) as Record<string, unknown>)} />}
          <ErrorMessage error={pollError} />
        </div>
      )}

      {chapters.length === 0 ? (
        <EmptyState icon={NotebookPen} title={t('chapters.empty')} />
      ) : (
        <div className="table-wrap">
          <table className="table compact">
            <thead>
              <tr>
                <th className="num">#</th>
                <th>{t('chapters.title')}</th>
                <th>{t('ui.status')}</th>
                <th className="num">{t('ui.wordsColumn')}</th>
                <th>{t('ui.progress')}</th>
              </tr>
            </thead>
            <tbody>
              {chapters.map((c) => {
                const own = issues.filter((i) => i.chapters.includes(c.number))
                const step = STATUS_STEPS.indexOf(c.status) + 1
                return (
                  <Fragment key={c.number}>
                    <tr>
                      <td className="num">{c.number}</td>
                      <td className="title">
                        <Link to={chapterUrl(c.number)}>{c.title || t('chapters.label', { number: c.number })}</Link>
                      </td>
                      <td>
                        <span className={`badge chapter-${c.status}`}>{t(`chapterStatus.${c.status}`)}</span>{' '}
                        {c.open_issues > 0 && (
                          <span className="badge chapter-issue">{t('chapters.issuesBadge', { count: c.open_issues })}</span>
                        )}
                      </td>
                      <td className="num">{fmt.number(c.word_count)}</td>
                      <td>
                        <span className="meter" title={t(`chapterStatus.${c.status}`)}>
                          <span style={{ width: `${(step / STATUS_STEPS.length) * 100}%` }} />
                        </span>
                      </td>
                    </tr>
                    {own.length > 0 && (
                      <tr className="detail">
                        <td />
                        <td colSpan={4}>
                          <ul className="issue-list">
                            {own.map((issue) => (
                              <li key={issue.id}>
                                <span className="badge">{t(`findingCategory.${issue.category}`, { defaultValue: issue.category })}</span>{' '}
                                {issue.explanation}{' '}
                                {c.version_count > 0 && (
                                  <button className="small" onClick={() => navigate(`${chapterUrl(c.number)}?fix=${issue.id}`)}>
                                    {t('chapters.fixIssue')}
                                  </button>
                                )}
                              </li>
                            ))}
                          </ul>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
            <tfoot>
              <tr>
                <td />
                <td colSpan={2}>{t('ui.chaptersCount', { count: chapters.length })}</td>
                <td className="num">{fmt.number(totalWords)}</td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}

      {!isTranslation && (
        // What is typed while the chapter is created would become a second one
        <form className="stack new-chapter" inert={creating} onSubmit={create} {...newChapterAnchor}>
          <h3>{t('chapters.new', { number: chapters.length + 1 })}</h3>
          <label>
            {t('chapters.title')}
            <input value={values.title} onChange={(e) => edit({ title: e.target.value })} placeholder={t('chapters.titlePlaceholder')} />
          </label>
          <label>
            {t('chapters.brief')}
            <textarea rows={4} value={values.brief} onChange={(e) => edit({ brief: e.target.value })} placeholder={t('chapters.briefPlaceholder')} />
          </label>
          <div className="row">
            <button type="submit" disabled={busy || creating}>{t('chapters.create')}</button>
          </div>
        </form>
      )}
      <ErrorMessage error={[error, createError, loadError]} />
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'chapters',
  labelKey: 'tabs.chapters',
  descKey: 'tabDesc.chapters',
  order: 10,
  group: 'write',
  icon: NotebookPen,
  commands: [
    { id: 'new', labelKey: 'chapters.newAction', icon: Plus, target: 'chapters#new-chapter', when: (p) => !p.translation_of },
  ],
  render: ({ project }) => (
    <div className="with-aside">
      <ChaptersTab project={project} />
      <ActivityFeed slug={project.slug} />
    </div>
  ),
}
