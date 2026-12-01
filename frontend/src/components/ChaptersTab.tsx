import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Chapter, type Project } from '../api'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'

export default function ChaptersTab({ project }: { project: Project }) {
  const slug = project.slug
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [chapters, setChapters] = useState<Chapter[]>([])
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [error, setError] = useState<unknown>(null)

  const reload = useCallback(() => api.listChapters(slug).then(setChapters).catch(setError), [slug])
  useEffect(() => {
    void reload()
  }, [reload])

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
      {!project.translation_of && <ScriptGateHint slug={slug} />}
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
