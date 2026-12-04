import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import type { Project } from '../api'
import { bibleApi } from '../bibleApi'
import { chaptersApi, type ChapterDetail } from '../chaptersApi'
import { outlineApi } from '../outlineApi'
import { translationApi } from '../translationApi'
import { useApiData } from '../useApi'
import ChapterApproval from './ChapterApproval'
import ChapterCheckSection from './ChapterCheckSection'
import ChapterEditor from './ChapterEditor'
import ClarifyCard from './ClarifyCard'
import ChapterHeader from './ChapterHeader'
import ChapterIssues from './ChapterIssues'
import ChapterBriefing from './ChapterBriefing'
import ChapterMeta from './ChapterMeta'
import ChapterProposals from './ChapterProposals'
import ChapterRevise from './ChapterRevise'
import ChapterVersions from './ChapterVersions'
import CraftPanel from './CraftPanel'
import AutopilotPanel from './AutopilotPanel'
import BetaChapterPanel from './BetaChapterPanel'
import StylePanel from './StylePanel'
import Collapsible from './ui/Collapsible'
import { useCostEstimate } from './useCosts'
import { ErrorMessage } from './ErrorMessage'
import { selectInEditor } from './editorSelection'
import { useChapterActions } from './useChapterActions'
import { useChapterCheck } from './useChapterCheck'

type Props = { project: Project; number: number }

export default function ChapterView({ project, number }: Props) {
  const { t } = useTranslation()
  const [searchParams] = useSearchParams()
  const fixParam = Number(searchParams.get('fix')) || null
  const fixStarted = useRef(false)
  const expandParam = searchParams.get('expand') === '1'
  const expandStarted = useRef(false)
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
  // Word target of this chapter from the book plan (within the length limits)
  const targetData = useApiData(() => outlineApi.chapterTarget(slug, number), [slug, number])
  const rewriteCost = useCostEstimate(slug, 'rewrite', number, !!chapter?.version_count && chapter.status !== 'approved')
  const editorRef = useRef<HTMLTextAreaElement | null>(null)
  const [autopilotRunning, setAutopilotRunning] = useState(false)

  const apply = useCallback((detail: ChapterDetail) => {
    setChapter(detail)
    setTitle(detail.title)
    setBrief(detail.brief)
    setBeats(detail.beats)
    setContent(detail.content)
  }, [])

  const check = useChapterCheck({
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
  const { setReport } = check

  // Needed by the actions hook, which runs before the chapter is loaded
  const locked = chapter?.status === 'approved'
  const dirtyMeta = !!chapter && (title !== chapter.title || brief !== chapter.brief || beats !== chapter.beats)
  const dirtyContent = !!chapter && content.trim() !== chapter.content.trim()
  const { progress, run, saveMeta, write, stop, fixIssue, expand, dismissIssue, approvePlan, retranslateChapter, approve, removeChapter } =
    useChapterActions({
      slug,
      number,
      chapter,
      title,
      brief,
      beats,
      content,
      feedback,
      setFeedback,
      locked,
      dirtyMeta,
      dirtyContent,
      apply,
      check,
      rewriteCost,
      abortRef,
      setStreamText,
      setBusy,
      setNotice,
      setError,
    })

  const reloadChapter = useCallback(() => {
    chaptersApi.getChapter(slug, number).then(apply).catch(setError)
  }, [slug, number, apply])

  useEffect(() => {
    chaptersApi.getChapter(slug, number).then(apply).catch(setError)
    // Aborts the stream running at unmount; the controller is set by useChapterActions
    // eslint-disable-next-line react-hooks/exhaustive-deps
    return () => abortRef.current?.abort()
  }, [slug, number, apply])

  useEffect(() => {
    if (!isTranslation) return
    translationApi.sourceText(slug, number).then(setSource).catch(() => setSource(null))
  }, [isTranslation, slug, number])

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

  // From the Book tab's drift table: start the expansion once the chapter is loaded
  useEffect(() => {
    if (!chapter || !expandParam || expandStarted.current || chapter.version_count === 0) return
    expandStarted.current = true
    void expand()
    // expand only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, expandParam])

  if (!chapter) return <ErrorMessage error={error} />

  // The plan (title, notes, scene plan) is fixed once approved. Translations have no plan step.
  const planEditable = isTranslation ? !locked : chapter.status === 'planned'
  const canApprove = isTranslation || chapter.status === 'auto_checked'

  const showInEditor = (offset: number, length: number) =>
    selectInEditor(editorRef.current, offset, length, content.length)

  const target = targetData.data?.words ?? project.style.chapter_words
  const hasDraft = chapter.version_count > 0
  // Expanding aims at the plan target, at least the chapter minimum (as in the backend)
  const expandTarget = Math.max(target, project.length?.chapter_words_min ?? 0)

  return (
    <div className="stack chapter-view">
      <ChapterHeader slug={slug} status={chapter.status} isTranslation={isTranslation} />

      {!isTranslation && (
        <ChapterBriefing
          slug={slug}
          number={number}
          hasDraft={hasDraft}
          planKey={`${chapter.title}
${chapter.brief}
${chapter.beats}`}
        />
      )}

      {chapter.issues.length + (chapter.fixed_issues ?? []).length > 0 && (
        <ChapterIssues
          slug={slug}
          issues={chapter.issues}
          fixedIssues={chapter.fixed_issues ?? []}
          fixParam={fixParam}
          busy={busy}
          hasDraft={chapter.version_count > 0}
          dirty={content !== chapter.content}
          onFix={(issue, choice) => void fixIssue(issue, choice)}
          onDismiss={(issue) => void dismissIssue(issue)}
          onFixed={reloadChapter}
        />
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
        language={project.language}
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

      {!isTranslation && !locked && !hasDraft && <ClarifyCard slug={slug} number={number} />}

      <ChapterEditor
        slug={slug}
        number={number}
        chapter={chapter}
        editorRef={editorRef}
        content={content}
        setContent={setContent}
        streamText={streamText}
        progress={progress}
        target={target}
        expandTarget={expandTarget}
        hasDraft={hasDraft}
        locked={locked}
        isTranslation={isTranslation}
        autopilotRunning={autopilotRunning}
        dirtyContent={dirtyContent}
        busy={busy}
        notice={notice}
        error={error}
        onStop={stop}
        onRetranslate={() => void retranslateChapter()}
        onWrite={(exclude) => void write(false, exclude)}
        onExpand={() => void expand()}
        onSaveText={() => void run('content', () => chaptersApi.saveChapterContent(slug, number, content))}
        onAccepted={(detail) => {
          apply(detail)
          setReport(null)
        }}
        check={check}
        onFixIssue={(issue) => void fixIssue(issue)}
        onDismissIssue={(issue) => void dismissIssue(issue)}
      />

      {!locked && !isTranslation && chapter.status !== 'planned' && streamText === null && (
        <Collapsible id="autopilot" title={t('autopilot.heading')}>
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
        </Collapsible>
      )}

      {hasDraft && streamText === null && (
        <ChapterCheckSection
          slug={slug}
          number={number}
          content={content}
          locked={locked}
          isTranslation={isTranslation}
          busy={busy}
          check={check}
          onShow={showInEditor}
          dirty={dirtyContent}
          onFixed={reloadChapter}
        />
      )}

      {hasDraft && streamText === null && !isTranslation && (
        <Collapsible id="craft" title={t('craft.heading')}>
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
        </Collapsible>
      )}

      {hasDraft && streamText === null && !isTranslation && (
        <BetaChapterPanel
          // Reloads after a new version, so outdated reactions and fixed issues show
          key={chapter.version_count}
          slug={slug}
          number={number}
          onShow={showInEditor}
          onAdded={reloadChapter}
        />
      )}

      {hasDraft && streamText === null && (
        <Collapsible id="style" title={t('styleModel.panel')}>
          <StylePanel
            slug={slug}
            language={project.language}
            genre={project.genre}
            number={number}
            content={content}
            locked={locked}
            dirty={dirtyContent}
            onShow={showInEditor}
            onReplace={(original, replacement) => setContent((c) => c.replace(original, replacement))}
          />
        </Collapsible>
      )}

      {!locked && hasDraft && (
        <ChapterRevise
          isTranslation={isTranslation}
          feedback={feedback}
          setFeedback={setFeedback}
          costHint={rewriteCost.hint}
          busy={busy}
          autopilotRunning={autopilotRunning}
          onRetranslate={() => void retranslateChapter()}
          onRewrite={(withFeedback) => void write(withFeedback)}
        />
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

      <ChapterApproval
        locked={locked}
        isTranslation={isTranslation}
        summary={chapter.summary}
        hasDraft={hasDraft}
        canApprove={canApprove}
        busy={busy}
        autopilotRunning={autopilotRunning}
        onReopen={() => void run('reopen', () => chaptersApi.reopenChapter(slug, number))}
        onApprove={() => void approve()}
        onDelete={() => void removeChapter()}
      />
    </div>
  )
}
