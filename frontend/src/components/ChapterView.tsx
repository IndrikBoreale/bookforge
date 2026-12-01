import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  api,
  ApiError,
  CHAPTER_WORKFLOW,
  type ChapterDetail,
  type CheckReport,
  type DraftEvent,
  type Issue,
  type LogicIssue,
  type Project,
} from '../api'
import CheckPanel from './CheckPanel'
import CraftPanel from './CraftPanel'
import StateCheckPanel from './StateCheckPanel'
import DiffView from './DiffView'
import PassageRewrite from './PassageRewrite'
import StylePanel from './StylePanel'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'

type Props = { project: Project; number: number }

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

export default function ChapterView({ project, number }: Props) {
  const { t, i18n } = useTranslation()
  const errorText = useErrorText()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const quote = searchParams.get('q')
  const fixParam = Number(searchParams.get('fix')) || null
  const fixStarted = useRef(false)
  const slug = project.slug
  const isTranslation = !!project.translation_of
  const [source, setSource] = useState<{ title: string; content: string } | null>(null)
  const [chapter, setChapter] = useState<ChapterDetail | null>(null)
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [beats, setBeats] = useState('')
  const [content, setContent] = useState('')
  const [feedback, setFeedback] = useState('')
  const [streamText, setStreamText] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [viewVersion, setViewVersion] = useState<{ version: number; content: string } | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const editorRef = useRef<HTMLTextAreaElement | null>(null)
  const [report, setReport] = useState<CheckReport | null>(null)
  const [checkedContent, setCheckedContent] = useState<string | null>(null)
  const [checkError, setCheckError] = useState<unknown>(null)
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null)
  const [passageActive, setPassageActive] = useState(false)

  const apply = useCallback((detail: ChapterDetail) => {
    setChapter(detail)
    setTitle(detail.title)
    setBrief(detail.brief)
    setBeats(detail.beats)
    setContent(detail.content)
  }, [])

  useEffect(() => {
    api.getChapter(slug, number).then(apply).catch(setError)
    return () => abortRef.current?.abort()
  }, [slug, number, apply])

  useEffect(() => {
    if (!isTranslation) return
    api.sourceText(slug, number).then(setSource).catch(() => setSource(null))
  }, [isTranslation, slug, number])

  useEffect(() => {
    if (!chapter || !quote) return
    const el = editorRef.current
    if (!el) return
    const lower = chapter.content.toLowerCase()
    // Zitat exakt suchen, sonst über seine ersten Wörter
    let idx = lower.indexOf(quote.toLowerCase())
    let length = quote.length
    if (idx < 0) {
      const head = quote.split(/\s+/).slice(0, 4).join(' ').toLowerCase()
      idx = lower.indexOf(head)
      length = head.length
    }
    if (idx < 0) return
    el.focus()
    el.setSelectionRange(idx, idx + length)
    el.scrollTop = Math.max(0, (idx / Math.max(1, lower.length)) * el.scrollHeight - el.clientHeight / 3)
  }, [chapter, quote])

  useEffect(() => {
    if (!chapter || !fixParam || fixStarted.current) return
    const issue = chapter.issues.find((i) => i.id === fixParam)
    if (!issue || chapter.version_count === 0) return
    fixStarted.current = true
    document.getElementById(`issue-${issue.id}`)?.scrollIntoView({ block: 'center' })
    void fixIssue(issue)
    // fixIssue only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, fixParam])

  if (!chapter) return <ErrorMessage error={error} />

  const locked = chapter.status === 'approved'
  // The plan (title, notes, scene plan) is fixed once approved. Translations have no plan step.
  const planEditable = isTranslation ? !locked : chapter.status === 'planned'
  const canApprove = isTranslation || chapter.status === 'auto_checked'
  const stepIndex = CHAPTER_WORKFLOW.indexOf(chapter.status)
  const dirtyMeta = title !== chapter.title || brief !== chapter.brief || beats !== chapter.beats
  const dirtyContent = content.trim() !== chapter.content.trim()
  const words = countWords(streamText ?? content)
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  async function run(label: string, action: () => Promise<ChapterDetail | void>) {
    setError(null)
    setNotice(null)
    setBusy(label)
    try {
      const result = await action()
      if (result) apply(result)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  const saveMeta = () => api.updateChapter(slug, number, { title, brief, beats })

  async function runCheck() {
    setCheckError(null)
    setBusy('check')
    try {
      let current = content
      if (chapter && current.trim() !== chapter.content.trim() && !locked) {
        const saved = await api.saveChapterContent(slug, number, current)
        apply(saved)
        current = saved.content
      }
      setReport(await api.checkChapter(slug, number))
      setCheckedContent(current)
      setChapter(await api.getChapter(slug, number))
    } catch (err) {
      setCheckError(err)
    } finally {
      setBusy(null)
    }
  }

  function showIssue(issue: Issue) {
    const el = editorRef.current
    if (!el) return
    el.focus()
    el.setSelectionRange(issue.offset, issue.offset + issue.length)
    // Markierung in den sichtbaren Bereich scrollen
    const ratio = issue.offset / Math.max(1, content.length)
    el.scrollTop = Math.max(0, ratio * el.scrollHeight - el.clientHeight / 3)
  }

  function applyReplacement(issue: Issue, replacement: string) {
    const next = content.slice(0, issue.offset) + replacement + content.slice(issue.offset + issue.length)
    const delta = replacement.length - issue.length
    setContent(next)
    setCheckedContent(next)
    setReport((r) =>
      r && {
        ...r,
        issues: r.issues
          .filter((i) => i !== issue)
          .map((i) => (i.offset > issue.offset ? { ...i, offset: i.offset + delta } : i)),
        counts: { ...r.counts, [issue.kind]: (r.counts[issue.kind] ?? 1) - 1 },
      },
    )
  }

  function dropIssues(match: (i: Issue) => boolean) {
    setReport((r) => {
      if (!r) return r
      const issues = r.issues.filter((i) => !match(i))
      const counts: CheckReport['counts'] = {}
      for (const i of issues) counts[i.kind] = (counts[i.kind] ?? 0) + 1
      return { ...r, issues, counts }
    })
  }

  async function ignoreIssue(issue: Issue) {
    try {
      await api.ignoreIssue(slug, issue.rule_id, issue.text)
      const key = issue.text.trim().toLowerCase()
      dropIssues((i) => i.rule_id === issue.rule_id && i.text.trim().toLowerCase() === key)
    } catch (err) {
      setCheckError(err)
    }
  }

  async function addWord(issue: Issue) {
    try {
      await api.addDictionaryWord(slug, issue.text)
      const key = issue.text.toLowerCase()
      dropIssues((i) => (i.kind === 'spelling' || i.kind === 'name') && i.text.toLowerCase() === key)
    } catch (err) {
      setCheckError(err)
    }
  }

  async function runStream(
    start: (onEvent: (event: DraftEvent) => void, signal: AbortSignal) => Promise<void>,
    onDone?: () => void,
  ) {
    setError(null)
    setNotice(null)
    setBusy('draft')
    setStreamText('')
    const controller = new AbortController()
    abortRef.current = controller
    try {
      await start((event) => {
        if (event.type === 'text') setStreamText((s) => (s ?? '') + event.text)
        else if (event.type === 'status') setNotice(t(`progress.${event.code}`))
        else if (event.type === 'done') {
          apply(event.chapter)
          onDone?.()
          setReport(null)
          setNotice(event.warning ? errorText(new ApiError(event.warning.code, event.warning.params)) : null)
        } else if (event.type === 'error') setError(new ApiError(event.code, event.params))
      }, controller.signal)
    } catch (err) {
      if (!controller.signal.aborted) setError(err)
    } finally {
      setStreamText(null)
      setBusy(null)
      abortRef.current = null
    }
  }

  async function write(withFeedback: boolean) {
    await runStream(
      async (onEvent, signal) => {
        if (dirtyMeta) apply(await saveMeta())
        if (dirtyContent && chapter!.content) apply(await api.saveChapterContent(slug, number, content))
        await api.streamDraft(slug, number, withFeedback ? feedback : '', onEvent, signal)
      },
      () => setFeedback(''),
    )
  }

  async function fixIssue(issue: LogicIssue) {
    if (!confirm(t('chapter.confirmFix', { number }))) return
    await runStream(async (onEvent, signal) => {
      // Unsaved edits of an open chapter are kept as their own version first
      if (!locked && dirtyContent && chapter!.content) apply(await api.saveChapterContent(slug, number, content))
      await api.streamFix(slug, number, issue.id, onEvent, signal)
    })
  }

  async function dismissIssue(issue: LogicIssue) {
    await run('issue', async () => {
      await api.dismissIssue(slug, issue.id)
      return api.getChapter(slug, number)
    })
  }

  async function approvePlan() {
    if (!confirm(t('chapter.confirmApprovePlan', { number }))) return
    await run('plan', async () => {
      if (dirtyMeta) await saveMeta()
      return api.approvePlan(slug, number)
    })
  }

  const stale = report !== null && checkedContent !== null && content !== checkedContent

  async function retranslateChapter() {
    await run('retranslate', async () => {
      if (dirtyMeta) await saveMeta()
      if (dirtyContent && chapter!.content) await api.saveChapterContent(slug, number, content)
      const result = await api.retranslate(slug, number, feedback)
      setFeedback('')
      setReport(null)
      return result
    })
  }

  function stop() {
    abortRef.current?.abort()
  }

  async function approve() {
    if (dirtyMeta || dirtyContent) {
      if (!confirm(t('chapter.saveBeforeApprove'))) return
    } else if (
      !confirm(
        report && report.issues.length > 0 && !stale
          ? t('chapter.confirmApproveWithIssues', { number, n: report.issues.length })
          : t('chapter.confirmApprove', { number }),
      )
    )
      return
    await run('approve', async () => {
      if (dirtyMeta) await saveMeta()
      if (dirtyContent) await api.saveChapterContent(slug, number, content)
      return api.approveChapter(slug, number)
    })
  }

  async function removeChapter() {
    if (!confirm(t('chapter.confirmDelete', { number }))) return
    await run('delete', async () => {
      await api.deleteChapter(slug, number)
      navigate(`/projects/${encodeURIComponent(slug)}/chapters`)
    })
  }

  const target = project.style.chapter_words
  const hasDraft = chapter.version_count > 0

  return (
    <div className="stack chapter-view">
      <div className="row chapter-head">
        <Link to={`/projects/${encodeURIComponent(slug)}/chapters`}>← {t('chapter.back')}</Link>
        <span className={`badge chapter-${chapter.status}`}>{t(`chapterStatus.${chapter.status}`)}</span>
      </div>
      {!isTranslation && (
        <ol className="workflow-steps">
          {CHAPTER_WORKFLOW.map((step, i) => (
            <li key={step} className={i < stepIndex ? 'done' : i === stepIndex ? 'current' : undefined}>
              {t(`workflow.${step}`)}
            </li>
          ))}
        </ol>
      )}

      {chapter.issues.length > 0 && (
        <section className="card stack issues-card">
          <h3>{t('chapter.issues')}</h3>
          <p className="muted">{t('chapter.issuesIntro')}</p>
          <ul className="issue-list">
            {chapter.issues.map((issue) => (
              <li key={issue.id} id={`issue-${issue.id}`} className={issue.id === fixParam ? 'highlight' : undefined}>
                <div className="row">
                  <span className="badge">{t(`findingCategory.${issue.category}`, { defaultValue: issue.category })}</span>
                  <span className={`badge severity-${issue.severity}`}>{t(`severity.${issue.severity}`, { defaultValue: issue.severity })}</span>
                  {issue.chapters.length > 1 && (
                    <span className="muted">{t('chapter.issueChapters', { numbers: issue.chapters.join(', ') })}</span>
                  )}
                </div>
                {issue.quote && <blockquote>{issue.quote}</blockquote>}
                <p>{issue.explanation}</p>
                {issue.suggestion && (
                  <p className="muted">
                    {t('chapter.issueSuggestion')}: {issue.suggestion}
                  </p>
                )}
                <div className="row">
                  <button className="small" disabled={!!busy || chapter.version_count === 0} onClick={() => void fixIssue(issue)}>
                    {t('chapter.fixIssue')}
                  </button>
                  <button className="small secondary" disabled={!!busy} onClick={() => void dismissIssue(issue)}>
                    {t('chapter.dismissIssue')}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {isTranslation ? (
        <section className="card stack">
          <label>
            {t('chapters.label', { number })} · {t('chapters.title')}
            <input value={title} disabled={locked} onChange={(e) => setTitle(e.target.value)} />
          </label>
          {!locked && dirtyMeta && (
            <div className="row">
              <button className="secondary" disabled={!!busy} onClick={() => void run('meta', saveMeta)}>
                {t('common.save')}
              </button>
            </div>
          )}
          {source && (
            <details className="source-text">
              <summary>
                {t('translation.original')}
                {source.title && `: ${source.title}`}
              </summary>
              <div className="summary">{source.content}</div>
            </details>
          )}
        </section>
      ) : (
        <section className="card stack">
          <label>
            {t('chapters.label', { number })} · {t('chapters.title')}
            <input value={title} disabled={!planEditable} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label>
            {t('chapters.brief')}
            <textarea rows={3} value={brief} disabled={!planEditable} onChange={(e) => setBrief(e.target.value)} placeholder={t('chapters.briefPlaceholder')} />
          </label>
          <label>
            {t('chapter.beats')}
            <textarea rows={8} value={beats} disabled={!planEditable} onChange={(e) => setBeats(e.target.value)} placeholder={t('chapter.beatsPlaceholder')} />
          </label>
          {chapter.status === 'plan_approved' && !hasDraft && (
            <div className="row">
              <span className="muted">{t('chapter.planLocked')}</span>
              <button className="small secondary" disabled={!!busy} onClick={() => void run('plan', () => api.reopenPlan(slug, number))}>
                {t('chapter.reopenPlan')}
              </button>
            </div>
          )}
          {planEditable && (
            <div className="row">
              <button
                className="secondary"
                disabled={!!busy}
                onClick={() =>
                  void run('beats', async () => {
                    if (dirtyMeta) await saveMeta()
                    return api.generateBeats(slug, number)
                  })
                }
              >
                {busy === 'beats' ? t('chapter.working') : beats ? t('chapter.regenerateBeats') : t('chapter.generateBeats')}
              </button>
              <button className="secondary" disabled={!!busy || !dirtyMeta} onClick={() => void run('meta', saveMeta)}>
                {t('common.save')}
              </button>
            </div>
          )}
          {planEditable && (
            <>
              <p className="muted">{t('chapter.approvePlanIntro')}</p>
              <div className="row">
                <button disabled={!!busy || !(brief.trim() || beats.trim())} onClick={() => void approvePlan()}>
                  {busy === 'plan' ? t('chapter.working') : t('chapter.approvePlan')}
                </button>
              </div>
            </>
          )}
        </section>
      )}

      <section className="card stack">
        <div className="row spread">
          <h3>{t('chapter.text')}</h3>
          <span className="muted">{t('chapter.wordsOfTarget', { n: words, target })}</span>
        </div>
        {streamText !== null ? (
          <div className="live-text" aria-live="polite">
            {streamText || t('chapter.waiting')}
            <span className="cursor" />
          </div>
        ) : hasDraft ? (
          <textarea
            ref={editorRef}
            className="editor"
            rows={24}
            value={content}
            readOnly={locked || passageActive}
            onChange={(e) => setContent(e.target.value)}
            onSelect={(e) => {
              const el = e.currentTarget
              setSelection(el.selectionEnd > el.selectionStart ? { start: el.selectionStart, end: el.selectionEnd } : null)
            }}
          />
        ) : (
          <p className="muted">{t('chapter.noText')}</p>
        )}

        {!locked && (
          <div className="row">
            {busy === 'draft' ? (
              <button className="danger" onClick={stop}>{t('chapter.stop')}</button>
            ) : !hasDraft && isTranslation ? (
              <button disabled={!!busy} onClick={() => void retranslateChapter()}>
                {busy === 'retranslate' ? t('chapter.working') : t('translation.translateNow')}
              </button>
            ) : !hasDraft && chapter.status === 'planned' ? (
              <span className="hint">{t('chapter.planFirst')}</span>
            ) : !hasDraft ? (
              <button disabled={!!busy} onClick={() => void write(false)}>{t('chapter.write')}</button>
            ) : (
              <button className="secondary" disabled={!!busy || !dirtyContent} onClick={() => void run('content', () => api.saveChapterContent(slug, number, content))}>
                {t('chapter.saveText')}
              </button>
            )}
          </div>
        )}
        {notice && <p className="hint">{notice}</p>}
        <ErrorMessage error={error} />
        {!locked && hasDraft && !isTranslation && streamText === null && (
          <PassageRewrite
            slug={slug}
            number={number}
            content={content}
            selection={selection}
            disabled={!!busy}
            onActiveChange={setPassageActive}
            onAccepted={(detail) => {
              apply(detail)
              setSelection(null)
              setReport(null)
            }}
          />
        )}
      </section>

      {hasDraft && streamText === null && (
        <section className="card stack">
          <div className="row spread">
            <h3>{t('check.heading')}</h3>
            <button className="small secondary" disabled={!!busy} onClick={() => void runCheck()}>
              {busy === 'check' ? t('check.running') : report ? t('check.again') : t('check.run')}
            </button>
          </div>
          {!report && <p className="muted">{t('check.intro')}</p>}
          {report && (
            <CheckPanel
              report={report}
              content={content}
              stale={stale}
              locked={locked}
              onShow={showIssue}
              onApply={applyReplacement}
              onIgnore={(i) => void ignoreIssue(i)}
              onAddWord={(i) => void addWord(i)}
            />
          )}
          <ErrorMessage error={checkError} />
          {!isTranslation && number > 1 && <StateCheckPanel slug={slug} number={number} />}
        </section>
      )}

      {hasDraft && streamText === null && !isTranslation && (
        <section className="card stack">
          <h3>{t('craft.heading')}</h3>
          <CraftPanel
            slug={slug}
            number={number}
            content={content}
            language={project.language}
            locked={locked}
            ensureSaved={async () => {
              if (chapter && content.trim() !== chapter.content.trim() && !locked) {
                const saved = await api.saveChapterContent(slug, number, content)
                apply(saved)
                return saved.content
              }
              return content
            }}
            onShow={(offset, length) => {
              const el = editorRef.current
              if (!el) return
              el.focus()
              el.setSelectionRange(offset, offset + length)
              el.scrollTop = Math.max(0, (offset / Math.max(1, content.length)) * el.scrollHeight - el.clientHeight / 3)
            }}
            onUseFeedback={(text) => setFeedback((f) => (f.trim() ? `${f.trimEnd()}
${text}` : text))}
          />
        </section>
      )}

      {hasDraft && streamText === null && (
        <section className="card stack">
          <h3>{t('styleModel.panel')}</h3>
          <StylePanel
            slug={slug}
            number={number}
            content={content}
            locked={locked}
            dirty={dirtyContent}
            onShow={(offset, length) => {
              const el = editorRef.current
              if (!el) return
              el.focus()
              el.setSelectionRange(offset, offset + length)
              el.scrollTop = Math.max(0, (offset / Math.max(1, content.length)) * el.scrollHeight - el.clientHeight / 3)
            }}
            onReplace={(original, replacement) => setContent((c) => c.replace(original, replacement))}
          />
        </section>
      )}

      {!locked && hasDraft && isTranslation && (
        <section className="card stack">
          <h3>{t('translation.retranslate')}</h3>
          <textarea rows={3} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder={t('translation.feedbackPlaceholder')} />
          <div className="row">
            <button className="secondary" disabled={!!busy} onClick={() => void retranslateChapter()}>
              {busy === 'retranslate' ? t('chapter.working') : feedback.trim() ? t('translation.retranslateWithFeedback') : t('translation.retranslateFresh')}
            </button>
          </div>
        </section>
      )}

      {!locked && hasDraft && !isTranslation && (
        <section className="card stack">
          <h3>{t('chapter.revise')}</h3>
          <textarea rows={4} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder={t('chapter.feedbackPlaceholder')} />
          <div className="row">
            <button className="secondary" disabled={!!busy || !feedback.trim()} onClick={() => void write(true)}>
              {t('chapter.rewrite')}
            </button>
            <button className="secondary" disabled={!!busy} onClick={() => void write(false)}>
              {t('chapter.rewriteFresh')}
            </button>
          </div>
        </section>
      )}

      {hasDraft && !isTranslation && (
        <section className="card stack">
          <div className="row spread">
            <h3>{t('chapter.proposals')}</h3>
            {!locked && (
              <button className="small secondary" disabled={!!busy} onClick={() => void run('extract', () => api.extractEntities(slug, number))}>
                {busy === 'extract' ? t('chapter.working') : t('chapter.extractAgain')}
              </button>
            )}
          </div>
          {chapter.proposed_entities.length === 0 ? (
            <p className="muted">{locked ? t('chapter.proposalsDone') : t('chapter.noProposals')}</p>
          ) : (
            <>
              <p className="muted">{t('chapter.proposalsIntro')}</p>
              <ul className="entity-list">
                {chapter.proposed_entities.map((e) => (
                  <li key={e.id} className="proposed">
                    <div className="entity-head">
                      <span className="badge">{t(`entityType.${e.type}`)}</span>
                      <strong>{e.name}</strong>
                      {e.aliases.length > 0 && <span className="muted">({e.aliases.join(', ')})</span>}
                    </div>
                    {e.description && <p>{e.description}</p>}
                    <div className="row">
                      <button className="small" onClick={() => void run('entity', async () => {
                        await api.updateEntity(slug, e.id, { status: 'confirmed' })
                        return api.getChapter(slug, number)
                      })}>{t('bible.confirm')}</button>
                      <button className="small danger" onClick={() => void run('entity', async () => {
                        await api.deleteEntity(slug, e.id)
                        return api.getChapter(slug, number)
                      })}>{t('chapter.reject')}</button>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}

      {chapter.versions.length > 0 && (
        <section className="card stack">
          <h3>{t('chapter.versions')}</h3>
          <ul className="version-list">
            {chapter.versions.map((v) => (
              <li key={v.version}>
                <button className="link" onClick={() => void api.getVersion(slug, number, v.version).then(setViewVersion).catch(setError)}>
                  {t('chapter.version', { v: v.version })}
                </button>
                <span className="badge">{t(`versionKind.${v.kind}`)}</span>
                <span className="muted">{dateFmt.format(new Date(v.created_at))} · {t('chapters.words', { n: v.word_count })}</span>
                {v.feedback && <span className="muted feedback">„{v.feedback}“</span>}
              </li>
            ))}
          </ul>
          {chapter.versions.length > 1 || dirtyContent ? (
            <details className="diff-details">
              <summary>{t('diff.heading')}</summary>
              <DiffView slug={slug} number={number} versions={chapter.versions} content={content} />
            </details>
          ) : null}
          {viewVersion && (
            <div className="stack version-preview">
              <div className="row spread">
                <strong>{t('chapter.version', { v: viewVersion.version })}</strong>
                <div className="row">
                  {!locked && (
                    <button className="small secondary" onClick={() => { setContent(viewVersion.content); setViewVersion(null) }}>
                      {t('chapter.restore')}
                    </button>
                  )}
                  <button className="small secondary" onClick={() => setViewVersion(null)}>{t('common.cancel')}</button>
                </div>
              </div>
              <pre className="preview">{viewVersion.content}</pre>
            </div>
          )}
        </section>
      )}

      <section className="card stack">
        {locked ? (
          <>
            {chapter.summary && (
              <>
                <h3>{t('chapter.summary')}</h3>
                <div className="summary">{chapter.summary}</div>
              </>
            )}
            <div className="row">
              <button className="secondary" disabled={!!busy} onClick={() => void run('reopen', () => api.reopenChapter(slug, number))}>
                {t('chapter.reopen')}
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="muted">{isTranslation ? t('translation.approveIntro') : t('chapter.approveIntro')}</p>
            {hasDraft && !canApprove && <p className="hint">{t('chapter.autoCheckFirst')}</p>}
            <div className="row">
              <button disabled={!!busy || !hasDraft || !canApprove} onClick={() => void approve()}>
                {busy === 'approve' ? t('chapter.working') : t('chapter.approve')}
              </button>
              <button className="danger" disabled={!!busy} onClick={() => void removeChapter()}>
                {t('chapter.delete')}
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  )
}
