import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Chapter, type LogicIssue, type PlanningStatus, type Project } from '../api'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'

const REQUIREMENTS = ['script', 'outline', 'bible', 'timeline'] as const

export default function ChaptersTab({ project }: { project: Project }) {
  const slug = project.slug
  const isTranslation = !!project.translation_of
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [issues, setIssues] = useState<LogicIssue[]>([])
  const [planning, setPlanning] = useState<PlanningStatus | null>(null)
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [progress, setProgress] = useState<{ number: number; done: number; total: number } | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const stopRef = useRef(false)

  const reload = useCallback(
    () =>
      Promise.all([
        api.listChapters(slug),
        api.listIssues(slug, 'open'),
        isTranslation ? Promise.resolve(null) : api.planningStatus(slug),
      ])
        .then(([list, open, plan]) => {
          setChapters(list)
          setIssues(open)
          setPlanning(plan)
        })
        .catch(setError),
    [slug, isTranslation],
  )

  useEffect(() => {
    void reload()
    return () => {
      stopRef.current = true
    }
  }, [reload])

  const totalWords = chapters.reduce((sum, c) => sum + c.word_count, 0)
  const num = new Intl.NumberFormat(i18n.language)
  const withoutBeats = chapters.filter((c) => c.status === 'planned' && !c.beats.trim())
  const chapterUrl = (n: number) => `/projects/${encodeURIComponent(slug)}/chapters/${n}`

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const chapter = await api.createChapter(slug, { title: title.trim(), brief })
      navigate(chapterUrl(chapter.number))
    } catch (err) {
      setError(err)
    }
  }

  async function planFromOutline() {
    setError(null)
    setNotice(null)
    setBusy('plan')
    try {
      await api.planChapters(slug)
      await reload()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  /** Scene plans one chapter after another, so the author sees progress and can stop. */
  async function generateBeats() {
    setError(null)
    setNotice(null)
    setBusy('beats')
    stopRef.current = false
    const todo = withoutBeats.map((c) => c.number)
    try {
      for (const [i, number] of todo.entries()) {
        if (stopRef.current) break
        setProgress({ number, done: i, total: todo.length })
        await api.generateBeats(slug, number)
      }
      if (!stopRef.current) setNotice(t('planning.done'))
    } catch (err) {
      setError(err)
    } finally {
      setProgress(null)
      setBusy(null)
      await reload()
    }
  }

  return (
    <section className="card">
      <p className="muted">{isTranslation ? t('translation.chaptersIntro') : t('chapters.intro')}</p>
      {!isTranslation && <ScriptGateHint slug={slug} />}

      {!isTranslation && planning && (
        <div className="stack planning">
          <h3>{t('planning.heading')}</h3>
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
          <p className="muted">
            {planning.unplanned.length > 0
              ? t('planning.unplanned', { count: planning.unplanned.length })
              : t('planning.allPlanned')}
          </p>
          {progress ? (
            <div className="row">
              <span className="hint">{t('planning.progress', { number: progress.number, done: progress.done + 1, total: progress.total })}</span>
              <button className="small danger" onClick={() => (stopRef.current = true)}>
                {t('planning.stop')}
              </button>
            </div>
          ) : (
            <div className="row">
              <button disabled={!!busy || !planning.ready || planning.unplanned.length === 0} onClick={() => void planFromOutline()}>
                {busy === 'plan' ? t('chapter.working') : t('planning.create')}
              </button>
              {withoutBeats.length > 0 && (
                <button className="secondary" disabled={!!busy} onClick={() => void generateBeats()}>
                  {t('planning.beats', { count: withoutBeats.length })}
                </button>
              )}
            </div>
          )}
          {notice && <p className="hint">{notice}</p>}
        </div>
      )}

      {chapters.length === 0 ? (
        <p className="muted">{t('chapters.empty')}</p>
      ) : (
        <>
          <ol className="chapter-list">
            {chapters.map((c) => {
              const own = issues.filter((i) => i.chapters.includes(c.number))
              return (
                <li key={c.number} className={c.status}>
                  <Link to={chapterUrl(c.number)}>
                    {t('chapters.label', { number: c.number })}
                    {c.title && `: ${c.title}`}
                  </Link>
                  <span className={`badge chapter-${c.status}`}>{t(`chapterStatus.${c.status}`)}</span>
                  {c.open_issues > 0 && (
                    <span className="badge chapter-issue">{t('chapters.issuesBadge', { count: c.open_issues })}</span>
                  )}
                  <span className="muted">{t('chapters.words', { n: num.format(c.word_count) })}</span>
                  {own.length > 0 && (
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
                  )}
                </li>
              )
            })}
          </ol>
          <p className="muted">{t('chapters.total', { n: num.format(totalWords) })}</p>
        </>
      )}

      {!isTranslation && (
        <form className="stack new-chapter" onSubmit={create}>
          <h3>{t('chapters.new', { number: chapters.length + 1 })}</h3>
          <label>
            {t('chapters.title')}
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t('chapters.titlePlaceholder')} />
          </label>
          <label>
            {t('chapters.brief')}
            <textarea rows={4} value={brief} onChange={(e) => setBrief(e.target.value)} placeholder={t('chapters.briefPlaceholder')} />
          </label>
          <div className="row">
            <button type="submit" disabled={!!busy}>{t('chapters.create')}</button>
          </div>
        </form>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}
