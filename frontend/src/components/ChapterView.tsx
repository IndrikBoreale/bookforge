import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { bibleApi } from '../bibleApi'
import { chaptersApi, CHAPTER_WORKFLOW, type ChapterDetail, type DraftEvent, type LogicIssue } from '../chaptersApi'
import { type Issue } from '../checksApi'
import { translationApi } from '../translationApi'
import ChapterMeta from './ChapterMeta'
import ChapterProposals from './ChapterProposals'
import ChapterVersions from './ChapterVersions'
import CheckPanel from './CheckPanel'
import CraftPanel from './CraftPanel'
import AutopilotPanel from './AutopilotPanel'
import StateCheckPanel from './StateCheckPanel'
import PassageRewrite from './PassageRewrite'
import StylePanel from './StylePanel'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import { useErrorText } from './useErrorText'
import { selectInEditor } from './editorSelection'
import { useChapterCheck } from './useChapterCheck'

type Props = { project: Project; number: number }

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

export default function ChapterView({ project, number }: Props) {
  const { t } = useTranslation()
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
  const abortRef = useRef<AbortController | null>(null)
  const rewriteCost = useCostEstimate(slug, 'rewrite', number, !!chapter?.version_count && chapter.status !== 'approved')
  const editorRef = useRef<HTMLTextAreaElement | null>(null)
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null)
  const [passageActive, setPassageActive] = useState(false)
  const [autopilotRunning, setAutopilotRunning] = useState(false)

  const apply = useCallback((detail: ChapterDetail) => {
    setChapter(detail)
    setTitle(detail.title)
    setBrief(detail.brief)
    setBeats(detail.beats)
    setContent(detail.content)
  }, [])

  const { report, setReport, checkError, stale, runCheck, applyReplacement, ignoreIssue, addWord } = useChapterCheck({
    slug,
    number,
    chapter,
    content,
    setContent,
    locked: chapter?.status === 'approved',
    apply,
    setBusy,
    // Only the status changes; title, notes and editor text stay as they are
    onChecked: () => void chaptersApi.getChapter(slug, number).then(setChapter).catch(setError),
  })

  const reloadChapter = useCallback(() => {
    chaptersApi.getChapter(slug, number).then(apply).catch(setError)
  }, [slug, number, apply])

  useEffect(() => {
    chaptersApi.getChapter(slug, number).then(apply).catch(setError)
    return () => abortRef.current?.abort()
  }, [slug, number, apply])

  useEffect(() => {
    if (!isTranslation) return
    translationApi.sourceText(slug, number).then(setSource).catch(() => setSource(null))
  }, [isTranslation, slug, number])

  useEffect(() => {
    if (!chapter || !quote) return
    const el = editorRef.current
    if (!el) return
    const lower = chapter.content.toLowerCase()
    // Search for the quote exactly, otherwise by its first words
    let idx = lower.indexOf(quote.toLowerCase())
    let length = quote.length
    if (idx < 0) {
      const head = quote.split(/\s+/).slice(0, 4).join(' ').toLowerCase()
      idx = lower.indexOf(head)
      length = head.length
    }
    if (idx < 0) return
    selectInEditor(el, idx, length, lower.length)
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

  const saveMeta = () => chaptersApi.updateChapter(slug, number, { title, brief, beats })

  const showInEditor = (offset: number, length: number) =>
    selectInEditor(editorRef.current, offset, length, content.length)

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
    if (chapter?.version_count && !rewriteCost.confirmBudget()) return
    await runStream(
      async (onEvent, signal) => {
        if (dirtyMeta) apply(await saveMeta())
        if (dirtyContent && chapter!.content) apply(await chaptersApi.saveChapterContent(slug, number, content))
        await chaptersApi.streamDraft(slug, number, withFeedback ? feedback : '', onEvent, signal)
      },
      () => setFeedback(''),
    )
  }

  async function fixIssue(issue: LogicIssue) {
    if (!confirm(t('chapter.confirmFix', { number }))) return
    await runStream(async (onEvent, signal) => {
      // Unsaved edits of an open chapter are kept as their own version first
      if (!locked && dirtyContent && chapter!.content) apply(await chaptersApi.saveChapterContent(slug, number, content))
      await chaptersApi.streamFix(slug, number, issue.id, onEvent, signal)
    })
  }

  async function dismissIssue(issue: LogicIssue) {
    await run('issue', async () => {
      await chaptersApi.dismissIssue(slug, issue.id)
      return chaptersApi.getChapter(slug, number)
    })
  }

  async function approvePlan() {
    if (!confirm(t('chapter.confirmApprovePlan', { number }))) return
    await run('plan', async () => {
      if (dirtyMeta) await saveMeta()
      return chaptersApi.approvePlan(slug, number)
    })
  }

  async function retranslateChapter() {
    if (!rewriteCost.confirmBudget()) return
    await run('retranslate', async () => {
      if (dirtyMeta) await saveMeta()
      if (dirtyContent && chapter!.content) await chaptersApi.saveChapterContent(slug, number, content)
      const result = await translationApi.retranslate(slug, number, feedback)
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
      if (dirtyContent) await chaptersApi.saveChapterContent(slug, number, content)
      return chaptersApi.approveChapter(slug, number)
    })
  }

  async function removeChapter() {
    if (!confirm(t('chapter.confirmDelete', { number }))) return
    await run('delete', async () => {
      await chaptersApi.deleteChapter(slug, number)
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

      <ChapterMeta
        number={number}
        isTranslation={isTranslation}
        locked={locked}
        planEditable={planEditable}
        planApproved={chapter.status === 'plan_approved' && !hasDraft}
        busy={busy}
        dirtyMeta={dirtyMeta}
        title={title}
        setTitle={setTitle}
        brief={brief}
        setBrief={setBrief}
        beats={beats}
        setBeats={setBeats}
        source={source}
        onSave={() => void run('meta', saveMeta)}
        onGenerateBeats={() =>
          void run('beats', async () => {
            if (dirtyMeta) await saveMeta()
            return chaptersApi.generateBeats(slug, number)
          })
        }
        onApprovePlan={() => void approvePlan()}
        onReopenPlan={() => void run('plan', () => chaptersApi.reopenPlan(slug, number))}
      />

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
            readOnly={locked || passageActive || autopilotRunning}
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
              <button className="secondary" disabled={!!busy || !dirtyContent} onClick={() => void run('content', () => chaptersApi.saveChapterContent(slug, number, content))}>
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

      {!locked && !isTranslation && chapter.status !== 'planned' && streamText === null && (
        <section className="card stack">
          <h3>{t('autopilot.heading')}</h3>
          <AutopilotPanel
            slug={slug}
            number={number}
            hasDraft={hasDraft}
            ensureSaved={async () => {
              if (dirtyMeta) apply(await saveMeta())
              if (dirtyContent && chapter.content) apply(await chaptersApi.saveChapterContent(slug, number, content))
            }}
            onRunningChange={setAutopilotRunning}
            onFinished={reloadChapter}
            onShow={showInEditor}
          />
        </section>
      )}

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
              onShow={(issue: Issue) => showInEditor(issue.offset, issue.length)}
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
                const saved = await chaptersApi.saveChapterContent(slug, number, content)
                apply(saved)
                return saved.content
              }
              return content
            }}
            onShow={showInEditor}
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
            onShow={showInEditor}
            onReplace={(original, replacement) => setContent((c) => c.replace(original, replacement))}
          />
        </section>
      )}

      {!locked && hasDraft && isTranslation && (
        <section className="card stack">
          <h3>{t('translation.retranslate')}</h3>
          <textarea rows={3} value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder={t('translation.feedbackPlaceholder')} />
          {rewriteCost.hint}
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
          {rewriteCost.hint}
          <div className="row">
            <button className="secondary" disabled={!!busy || autopilotRunning || !feedback.trim()} onClick={() => void write(true)}>
              {t('chapter.rewrite')}
            </button>
            <button className="secondary" disabled={!!busy || autopilotRunning} onClick={() => void write(false)}>
              {t('chapter.rewriteFresh')}
            </button>
          </div>
        </section>
      )}

      {hasDraft && !isTranslation && (
        <ChapterProposals
          chapter={chapter}
          locked={locked}
          busy={busy}
          onExtract={() => void run('extract', () => chaptersApi.extractEntities(slug, number))}
          onConfirm={(id) =>
            void run('entity', async () => {
              await bibleApi.updateEntity(slug, id, { status: 'confirmed' })
              return chaptersApi.getChapter(slug, number)
            })
          }
          onReject={(id) =>
            void run('entity', async () => {
              await bibleApi.deleteEntity(slug, id)
              return chaptersApi.getChapter(slug, number)
            })
          }
        />
      )}

      {chapter.versions.length > 0 && (
        <ChapterVersions
          slug={slug}
          number={number}
          chapter={chapter}
          content={content}
          dirtyContent={dirtyContent}
          locked={locked}
          onRestore={setContent}
          onError={setError}
        />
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
              <button className="secondary" disabled={!!busy} onClick={() => void run('reopen', () => chaptersApi.reopenChapter(slug, number))}>
                {t('chapter.reopen')}
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="muted">{isTranslation ? t('translation.approveIntro') : t('chapter.approveIntro')}</p>
            {hasDraft && !canApprove && <p className="hint">{t('chapter.autoCheckFirst')}</p>}
            <div className="row">
              <button disabled={!!busy || !hasDraft || !canApprove || autopilotRunning} onClick={() => void approve()}>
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
