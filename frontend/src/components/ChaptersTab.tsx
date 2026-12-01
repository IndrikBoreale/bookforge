import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Chapter, type Project, type ScriptReviewStatus } from '../api'
import { ErrorMessage } from './ErrorMessage'

export default function ChaptersTab({ project }: { project: Project }) {
  const slug = project.slug
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [script, setScript] = useState<{ status: ScriptReviewStatus; open: number } | null>(null)

  const reload = useCallback(() => api.listChapters(slug).then(setChapters).catch(setError), [slug])
  useEffect(() => {
    void reload()
  }, [reload])
  useEffect(() => {
    if (project.translation_of) return
    api
      .getScriptReview(slug)
      .then((r) => setScript({ status: r.status, open: r.open_count }))
      .catch(() => setScript(null))
  }, [slug, project.translation_of])
  const scriptBlocked =
    script && (script.status === 'not_analyzed' || script.status === 'stale' || script.status === 'needs_resolution')

  const openChapter = chapters.find((c) => c.status !== 'approved')
  const totalWords = chapters.reduce((sum, c) => sum + c.word_count, 0)
  const num = new Intl.NumberFormat(i18n.language)

  async function create(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const chapter = await api.createChapter(slug, { title: title.trim(), brief })
      navigate(`/projects/${encodeURIComponent(slug)}/chapters/${chapter.number}`)
    } catch (err) {
      setError(err)
    }
  }

  return (
    <section className="card">
      <p className="muted">{project.translation_of ? t('translation.chaptersIntro') : t('chapters.intro')}</p>
      {scriptBlocked && (
        <p className="hint" role="status">
          {t(`scriptReview.blocked.${script.status}`, { count: script.open })}{' '}
          <Link to={`/projects/${encodeURIComponent(slug)}/script`}>{t('scriptReview.openScript')}</Link>
        </p>
      )}
      {chapters.length === 0 ? (
        <p className="muted">{t('chapters.empty')}</p>
      ) : (
        <>
          <ol className="chapter-list">
            {chapters.map((c) => (
              <li key={c.number} className={c.status}>
                <Link to={`/projects/${encodeURIComponent(slug)}/chapters/${c.number}`}>
                  {t('chapters.label', { number: c.number })}
                  {c.title && `: ${c.title}`}
                </Link>
                <span className={`badge chapter-${c.status}`}>{t(`chapterStatus.${c.status}`)}</span>
                <span className="muted">{t('chapters.words', { n: num.format(c.word_count) })}</span>
              </li>
            ))}
          </ol>
          <p className="muted">{t('chapters.total', { n: num.format(totalWords) })}</p>
        </>
      )}

      {project.translation_of ? null : openChapter ? (
        <p className="hint">{t('chapters.finishFirst', { number: openChapter.number })}</p>
      ) : (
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
            <button type="submit">{t('chapters.create')}</button>
          </div>
        </form>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}
