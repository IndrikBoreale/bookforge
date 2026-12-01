import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import {
  api,
  ApiError,
  type BookInfo,
  type BookReport,
  type ExportFormat,
  type Preflight,
  type Project,
} from '../api'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'

type Props = { project: Project; onSaved: (p: Project) => void }

export default function BookTab({ project, onSaved }: Props) {
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const navigate = useNavigate()
  const [translation, setTranslation] = useState<Project | null>(null)
  const [translationError, setTranslationError] = useState<unknown>(null)
  const slug = project.slug
  const base = `/projects/${encodeURIComponent(slug)}`
  const [info, setInfo] = useState<BookInfo>(project.book)
  const [currentYear] = useState(() => new Date().getFullYear())
  const [saved, setSaved] = useState(false)
  const [report, setReport] = useState<BookReport | null>(null)
  const [preflight, setPreflight] = useState<Preflight | null>(null)
  const [withClaude, setWithClaude] = useState(true)
  const reviewCost = useCostEstimate(project.slug, 'review', undefined, withClaude)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [reviewError, setReviewError] = useState<unknown>(null)
  const [exportError, setExportError] = useState<unknown>(null)

  const loadPreflight = useCallback(() => api.getPreflight(slug).then(setPreflight).catch(setExportError), [slug])

  useEffect(() => {
    api.getBookReview(slug).then(setReport).catch(setReviewError)
    if (!project.translation_of && project.language === 'de') {
      api.getTranslationOf(slug).then(setTranslation).catch(setTranslationError)
    }
    void loadPreflight()
  }, [slug, loadPreflight, project.translation_of, project.language])

  async function saveInfo(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSaved(false)
    try {
      onSaved(await api.updateProject(slug, { book: info }))
      setSaved(true)
      await loadPreflight()
    } catch (err) {
      setError(err)
    }
  }

  async function review() {
    if (withClaude && !reviewCost.confirmBudget()) return
    setReviewError(null)
    setBusy('review')
    try {
      setReport(await api.runBookReview(slug, withClaude))
      await loadPreflight()
    } catch (err) {
      setReviewError(err)
    } finally {
      setBusy(null)
    }
  }

  async function download(fmt: ExportFormat) {
    setExportError(null)
    setBusy(fmt)
    try {
      const { blob, filename } = await api.exportBook(slug, fmt)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setExportError(err)
    } finally {
      setBusy(null)
    }
  }

  const field = (key: keyof BookInfo) => ({
    value: (info[key] ?? '') as string | number,
    onChange: (e: { target: { value: string } }) =>
      setInfo({
        ...info,
        [key]: key === 'copyright_year' ? (e.target.value ? Number(e.target.value) : null) : e.target.value,
      }),
  })

  const num = new Intl.NumberFormat(i18n.language)
  const pct = new Intl.NumberFormat(i18n.language, { style: 'percent', maximumFractionDigits: 0 })
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
  const chapterLink = (n: number, quote?: string) =>
    `${base}/chapters/${n}${quote ? `?q=${encodeURIComponent(quote)}` : ''}`

  return (
    <div className="stack">
      <section className="card">
        <h3>{t('book.info')}</h3>
        <form className="stack" onSubmit={saveInfo}>
          <div className="row">
            <label className="grow">
              {t('book.author')}
              <input {...field('author')} required />
            </label>
            <label>
              {t('book.year')}
              <input type="number" min={1900} max={2200} placeholder={String(currentYear)} {...field('copyright_year')} />
            </label>
          </div>
          <label>
            {t('book.subtitle')}
            <input {...field('subtitle')} />
          </label>
          <label>
            {t('book.imprint')}
            <textarea rows={4} placeholder={t('book.imprintPlaceholder')} {...field('imprint')} />
          </label>
          <label>
            {t('book.acknowledgements')}
            <textarea rows={3} {...field('acknowledgements')} />
          </label>
          <label>
            {t('book.aboutAuthor')}
            <textarea rows={3} {...field('about_author')} />
          </label>
          <div className="row">
            <button type="submit">{t('common.save')}</button>
            {saved && <span className="good">{t('common.saved')}</span>}
          </div>
          <ErrorMessage error={error} />
        </form>
      </section>

      <section className="card stack">
        <div className="row spread">
          <h3>{t('book.review')}</h3>
          <div className="row">
            <label className="check inline">
              <input type="checkbox" checked={withClaude} onChange={(e) => setWithClaude(e.target.checked)} />
              {t('book.withClaude')}
            </label>
            <button className="secondary" disabled={!!busy} onClick={() => void review()}>
              {busy === 'review' ? t('book.reviewing') : t('book.runReview')}
            </button>
          </div>
        </div>
        <p className="muted">{t('book.reviewIntro')}</p>
        {reviewCost.hint}
        <ErrorMessage error={reviewError} />
        {report && (
          <div className="stack">
            <p className="muted">{t('book.reviewedAt', { date: dateFmt.format(new Date(report.created_at)) })}</p>

            <h4>{t('book.continuity')}</h4>
            {report.continuity_error ? (
              <p className="error">{errorText(new ApiError(report.continuity_error.code, report.continuity_error.params ?? {}))}</p>
            ) : report.continuity === null ? (
              <p className="muted">{t('book.continuitySkipped')}</p>
            ) : report.continuity.length === 0 ? (
              <p className="good">{t('book.noFindings')}</p>
            ) : (
              <ul className="issue-list">
                {report.continuity.map((f, i) => (
                  <li key={i} className={`issue severity-${f.severity}`}>
                    <div className="issue-head">
                      <span className="badge">{t(`findingCategory.${f.category}`)}</span>
                      <span className="badge">{t(`severity.${f.severity}`)}</span>
                      {f.chapters.map((n) => (
                        <Link key={n} to={chapterLink(n, f.quote)}>
                          {t('chapters.label', { number: n })}
                        </Link>
                      ))}
                    </div>
                    {f.quote && <blockquote>{f.quote}</blockquote>}
                    <span>{f.explanation}</span>
                    {f.suggestion && <span className="muted">→ {f.suggestion}</span>}
                  </li>
                ))}
              </ul>
            )}

            {report.plan && (
              <>
                <h4>{t('book.plan')}</h4>
                {report.plan.open_threads.length === 0 && report.plan.open_setups.length === 0 ? (
                  <p className="good">{t('book.planClear')}</p>
                ) : (
                  <ul className="issue-list">
                    {report.plan.open_threads.map((th) => (
                      <li key={`t${th.id}`} className="issue severity-medium">
                        <div className="issue-head">
                          <span className="badge">{t('findingCategory.open_thread')}</span>
                          <span className="badge">{t(`threadStatus.${th.status}`)}</span>
                        </div>
                        <span>{th.title}</span>
                        {th.description && <span className="muted">{th.description}</span>}
                      </li>
                    ))}
                    {report.plan.open_setups.map((s) => (
                      <li key={`s${s.id}`} className="issue severity-medium">
                        <div className="issue-head">
                          <span className="badge">{t('book.openSetup')}</span>
                          {report.plan?.overdue_setups.some((o) => o.id === s.id) && (
                            <span className="badge warn">{t('book.overdue')}</span>
                          )}
                        </div>
                        <span>{s.description}</span>
                        {s.payoff && <span className="muted">→ {s.payoff}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}

            <h4>{t('book.checks')}</h4>
            {report.languagetool === 'unavailable' && <p className="hint">{t('check.ltUnavailable')}</p>}
            <table className="table">
              <thead>
                <tr>
                  <th>{t('book.chapter')}</th>
                  <th>{t('book.notes')}</th>
                  <th>{t('book.details')}</th>
                </tr>
              </thead>
              <tbody>
                {report.checks.map((c) => (
                  <tr key={c.number}>
                    <td>
                      <Link to={chapterLink(c.number)}>
                        {t('chapters.label', { number: c.number })}
                        {c.title && `: ${c.title}`}
                      </Link>
                    </td>
                    <td className={c.total ? '' : 'good'}>{c.total}</td>
                    <td className="muted">
                      {Object.entries(c.counts)
                        .map(([k, n]) => `${t(`issueKind.${k}`)} ${n}`)
                        .join(' · ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h4>{t('book.drift')}</h4>
            <table className="table">
              <thead>
                <tr>
                  <th>{t('book.chapter')}</th>
                  <th>{t('metrics.words')}</th>
                  <th>{t('book.sentenceMean')}</th>
                  <th>{t('metrics.dialogue')}</th>
                  <th>{t('book.flags')}</th>
                </tr>
              </thead>
              <tbody>
                {report.drift.map((r) => (
                  <tr key={r.number}>
                    <td>
                      <Link to={chapterLink(r.number)}>{t('chapters.label', { number: r.number })}</Link>
                    </td>
                    <td>{num.format(r.words)}</td>
                    <td>{num.format(r.sentence_length_mean)}</td>
                    <td>{pct.format(r.dialogue_ratio)}</td>
                    <td>
                      {r.flags.map((f) => (
                        <span key={f} className="badge warn">
                          {t(`driftFlag.${f}`)}
                        </span>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            <h4>{t('book.repetitions')}</h4>
            {report.repetitions.length === 0 ? (
              <p className="good">{t('book.noRepetitions')}</p>
            ) : (
              <ul className="repetition-list">
                {report.repetitions.map((r) => (
                  <li key={r.phrase}>
                    <span>„{r.phrase}{r.continues && ' …'}“</span>
                    <span className="muted">
                      {t('book.repetitionCount', { n: r.total })}:{' '}
                      {r.chapters.map((n, i) => (
                        <span key={n}>
                          {i > 0 && ', '}
                          <Link to={chapterLink(n, r.phrase)}>{n}</Link>
                        </span>
                      ))}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      <section className="card stack">
        <h3>{t('book.export')}</h3>
        <p className="muted">{t('book.exportIntro')}</p>
        {preflight && (
          <>
            <p>{t('book.exportSummary', { chapters: preflight.chapters, words: num.format(preflight.words) })}</p>
            {preflight.items.length > 0 && (
              <ul className="preflight">
                {preflight.items.map((item, i) => (
                  <li key={i} className={item.severity}>
                    <span className="badge">{t(`preflightSeverity.${item.severity}`)}</span>
                    {t(`errors.${item.code}`, item.params as Record<string, string>)}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        <div className="row">
          <button disabled={!!busy || !preflight?.ok} onClick={() => void download('docx')}>
            {busy === 'docx' ? t('book.exporting') : t('book.exportDocx')}
          </button>
          <button className="secondary" disabled={!!busy || !preflight?.ok} onClick={() => void download('epub')}>
            {t('book.exportEpub')}
          </button>
          <button className="secondary" disabled={!!busy || !preflight?.ok} onClick={() => void download('md')}>
            {t('book.exportMd')}
          </button>
        </div>
        <p className="hint">{t('book.kindleHint')}</p>
        <ErrorMessage error={exportError} />
      </section>

      {!project.translation_of && project.language === 'de' && (
        <section className="card stack">
          <h3>{t('translation.englishEdition')}</h3>
          {translation ? (
            <p>
              <Link to={`/projects/${encodeURIComponent(translation.slug)}/translation`}>
                {t('translation.open')}
              </Link>
            </p>
          ) : (
            <>
              <p className="muted">{t('translation.createIntro')}</p>
              <div className="row">
                <button
                  className="secondary"
                  onClick={() =>
                    void api
                      .createTranslation(slug)
                      .then((p) => navigate(`/projects/${encodeURIComponent(p.slug)}/translation`))
                      .catch(setTranslationError)
                  }
                >
                  {t('translation.create')}
                </button>
              </div>
            </>
          )}
          <ErrorMessage error={translationError} />
        </section>
      )}
    </div>
  )
}
