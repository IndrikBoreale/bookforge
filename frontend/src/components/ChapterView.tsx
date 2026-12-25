import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { chaptersApi, type ContextPart } from '../chaptersApi'
import { outlineApi } from '../outlineApi'
import { translationApi } from '../translationApi'
import { isShared } from '../variantsApi'
import { useApiData } from '../useApi'
import ChapterApproval from './ChapterApproval'
import ChapterEditor from './ChapterEditor'
import ClarifyCard from './ClarifyCard'
import ChapterBriefing from './ChapterBriefing'
import ChapterMeta from './ChapterMeta'
import ChapterPlanCard from './ChapterPlanCard'
import ChapterSteps from './ChapterSteps'
import ChapterToolRail from './ChapterToolRail'
import ChapterWorkspace from './ChapterWorkspace'
import { useBudgetConfirm, useCostEstimate } from './useCosts'
import { useDraftContext } from './useDraftContext'
import { ErrorMessage } from './ErrorMessage'
import { selectInEditor } from './editorSelection'
import { useChapterActions } from './useChapterActions'
import { useChapterCheck } from './useChapterCheck'
import { useChapterDraft } from './useChapterDraft'
import { useChapterLock } from './lockingRequests'
import { isPlanEditable, type ChapterCtx } from './chapterContext'
import UnfinishedText from './UnfinishedText'
import LeaveGuard from './ui/LeaveGuard'

type Props = { project: Project; number: number }

export default function ChapterView({ project, number }: Props) {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const fixParam = Number(searchParams.get('fix')) || null
  const fixStarted = useRef(false)
  const expandParam = searchParams.get('expand') === '1'
  const expandStarted = useRef(false)
  const slug = project.slug
  const isTranslation = !!project.translation_of
  const { data: source } = useApiData(
    () => (isTranslation ? translationApi.sourceText(slug, number).catch(() => null) : Promise.resolve(null)),
    [isTranslation, slug, number],
  )
  const { chapter, title, setTitle, brief, setBrief, beats, setBeats, content, setContent, showChapter, apply, locked, dirtyMeta, dirtyContent, ensureSaved: saveDraft } =
    useChapterDraft(slug, number, isTranslation)
  const [feedback, setFeedback] = useState('')
  const [ownBusy, setBusy] = useState<string | null>(null)
  // Running requests that store or replace the text without `busy` (`track`), and a passage
  const [requests, setRequests] = useState({ all: 0, locking: 0 })
  const [passageBusy, setPassageBusy] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  // Word target of this chapter from the book plan (within the length limits)
  const targetData = useApiData(() => outlineApi.chapterTarget(slug, number), [slug, number])
  const rewriteCost = useCostEstimate(slug, 'rewrite', number, !!chapter?.version_count && chapter.status !== 'approved')
  const editorRef = useRef<HTMLTextAreaElement | null>(null)
  const [autopilotRunning, setAutopilotRunning] = useState(false)
  // M25: what Claude receives for the first draft, shown in the editor; the step bar starts the draft
  const [exclude, setExclude] = useState<ContextPart[]>([])
  const canDraft = !!chapter && chapter.status !== 'approved' && chapter.version_count === 0 && !isTranslation && chapter.status !== 'planned'
  const context = useDraftContext(slug, number, exclude, canDraft)
  const confirmBudget = useBudgetConfirm()

  const track = useCallback<ChapterCtx['track']>(async (request, lockText = false) => {
    const count = (by: number) => setRequests((r) => ({ all: r.all + by, locking: r.locking + (lockText ? by : 0) }))
    count(1)
    try {
      return await request()
    } finally {
      count(-1)
    }
  }, [])
  const ensureSaved = () => track(saveDraft)

  const check = useChapterCheck({
    slug,
    number,
    content,
    setContent,
    ensureSaved,
    setBusy,
    // Only the status changes; title, notes and editor text stay as they are
    onChecked: () => void chaptersApi.getChapter(slug, number).then(showChapter).catch(setError),
  })
  const { setReport } = check

  const reloadChapter = useCallback(
    () => chaptersApi.getChapter(slug, number).then((detail) => apply(detail)).catch(setError),
    [slug, number, apply],
  )

  // Also a request of an earlier view of this chapter (the author left and came back) or of another page
  // keeps this one busy. Its outcome belongs here too; the reload follows a first load that may still be under way.
  const { lockingRequest, pollError, refresh } = useChapterLock({
    slug,
    number,
    chapter,
    busy: ownBusy !== null,
    dirty: dirtyMeta || dirtyContent,
    apply,
    showChapter,
    setError,
    onEnd: (result, failure) => {
      if (ownBusy !== null) return
      if (result) apply(result)
      else setError(failure)
      void reloadChapter()
    },
    onNotCompleted: (request) => setNotice(t(`chapter.notCompleted.${request}`)),
  })
  const { streamText, progress, run, saveMeta, write, stop, fixIssue, expand, dismissIssue, approvePlan, retranslateChapter, approve, removeChapter } =
    useChapterActions({
      slug,
      number,
      chapter,
      title,
      brief,
      beats,
      feedback,
      setFeedback,
      dirty: dirtyMeta || dirtyContent,
      ensureSaved,
      apply,
      showChapter,
      check,
      rewriteCost,
      setBusy,
      setNotice,
      setError,
      refresh,
    })

  const busy = ownBusy ?? lockingRequest

  useEffect(() => {
    chaptersApi.getChapter(slug, number).then((detail) => apply(detail)).catch(setError)
  }, [slug, number, apply])

  useEffect(() => {
    if (!chapter || !fixParam || fixStarted.current) return
    const issue = chapter.issues.find((i) => i.id === fixParam)
    if (!issue || chapter.version_count === 0) return
    fixStarted.current = true
    if (chapter.running) return // The page was reloaded: it joins what runs
    document.getElementById(`issue-${issue.id}`)?.scrollIntoView({ block: 'center' })
    void fixIssue(issue)
    // fixIssue only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, fixParam])

  // From the Book tab's drift table: start the expansion once the chapter is loaded
  useEffect(() => {
    if (!chapter || !expandParam || expandStarted.current || chapter.version_count === 0) return
    expandStarted.current = true
    if (chapter.running) return
    void expand()
    // expand only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, expandParam])

  if (!chapter) return <ErrorMessage error={error} />

  /** Save and leave: an error is shown in the chapter too, where the author may stay. */
  async function saveToLeave() {
    let failure: unknown = null
    await run('content', async () => {
      try {
        // `ensureSaved` skips a chapter that was approved elsewhere meanwhile
        if (locked) throw new ApiError('chapter.locked', { number })
        await ensureSaved()
      } catch (err) {
        failure = err
        throw err
      }
    })
    if (failure) throw failure
  }

  const planEditable = isPlanEditable(chapter, isTranslation)
  const approving = lockingRequest === 'approve'
  const textLocked = requests.locking > 0 || lockingRequest === 'draft'
  const canApprove = isTranslation || chapter.status === 'auto_checked'

  const showInEditor = (offset: number, length: number) =>
    selectInEditor(editorRef.current, offset, length, content.length)

  const target = targetData.data?.words ?? project.style.chapter_words
  const hasDraft = chapter.version_count > 0
  // Expanding aims at the plan target, at least the chapter minimum (as in the backend)
  const expandTarget = Math.max(target, project.length?.chapter_words_min ?? 0)

  // The open rail panel lives in the URL (`?panel=`); a `?fix=` link opens the check panel
  const panelParam = searchParams.get('panel') ?? (fixParam ? 'check' : null)
  const openPanel = (id: string | null) =>
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (id) next.set('panel', id)
        else {
          next.delete('panel')
          next.delete('fix')
        }
        return next
      },
      { replace: true },
    )

  const ctx: ChapterCtx = {
    project,
    slug,
    number,
    chapter,
    content,
    setContent,
    locked,
    isTranslation,
    hasDraft,
    streaming: streamText !== null,
    busy,
    approving: approving || textLocked,
    dirtyContent,
    check,
    autopilotRunning,
    setAutopilotRunning,
    ensureSaved,
    reloadChapter,
    track,
    showInEditor,
    feedback,
    setFeedback,
    rewriteHint: rewriteCost.hint,
    onRewrite: (withFeedback) => void write(withFeedback),
    onRetranslate: () => void retranslateChapter(),
    run,
    setError,
    fixParam,
    onFixIssue: (issue, choice) => void fixIssue(issue, choice),
    onDismissIssue: (issue) => void dismissIssue(issue),
  }

  return (
    <ChapterWorkspace
      steps={
        <ChapterSteps
          slug={slug}
          status={chapter.status}
          isTranslation={isTranslation}
          hasDraft={hasDraft}
          busy={busy}
          autopilotRunning={autopilotRunning}
          planReady={!!(brief.trim() || beats.trim())}
          onApprovePlan={() => void approvePlan()}
          onWrite={() => {
            if (isTranslation) return void retranslateChapter()
            if (context && !confirmBudget(context.estimate)) return
            void write(false, exclude)
          }}
          onCheck={() => {
            openPanel('check')
            void check.runCheck()
          }}
          onApprove={() => void approve()}
        />
      }
      plan={
        <ChapterPlanCard number={number} title={chapter.title} isTranslation={isTranslation} approved={chapter.status !== 'planned'} written={hasDraft}>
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
          <ChapterMeta
            number={number}
            isTranslation={isTranslation}
            locked={locked}
            planEditable={planEditable}
            planApproved={chapter.status === 'plan_approved' && !hasDraft}
            busy={busy}
            approving={approving}
            approvingPlan={ownBusy === 'plan'}
            generating={lockingRequest === 'beats'}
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
                await ensureSaved()
                return chaptersApi.generateBeats(slug, number)
              })
            }
            onReopenPlan={() => void run('plan', () => chaptersApi.reopenPlan(slug, number))}
          />
          {!isTranslation && !locked && !hasDraft && <ClarifyCard slug={slug} number={number} />}
        </ChapterPlanCard>
      }
      editor={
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
          approving={approving}
          textLocked={textLocked}
          notice={notice}
          unfinished={
            chapter.unfinished && (
              <UnfinishedText
                unfinished={chapter.unfinished}
                busy={!!busy}
                onSeen={() => void run('seen', () => chaptersApi.forgetUnfinished(slug, number).then(() => chaptersApi.getChapter(slug, number)))}
              />
            )
          }
          error={error ?? pollError}
          onStop={stop}
          context={context}
          exclude={exclude}
          setExclude={setExclude}
          onExpand={() => void expand()}
          onSaveText={() => void run('content', () => chaptersApi.saveChapterContent(slug, number, content))}
          onAccepted={(detail) => {
            apply(detail, true)
            setReport(null)
          }}
          check={check}
          onFixIssue={(issue) => void fixIssue(issue)}
          onDismissIssue={(issue) => void dismissIssue(issue)}
          onPassageBusy={setPassageBusy}
        />
      }
      footer={
        <>
          <LeaveGuard
            // The author has confirmed that a deleted chapter goes with its input
            dirty={(dirtyMeta || dirtyContent) && ownBusy !== 'delete'}
            busy={!!busy || requests.all > 0 || passageBusy || autopilotRunning}
            onSave={saveToLeave}
            onDiscard={() => {
              setTitle(chapter.title)
              setBrief(chapter.brief)
              setBeats(chapter.beats)
              setContent(chapter.content)
            }}
          />
          <ChapterApproval
            locked={locked}
            shared={isShared(project, number)}
            isTranslation={isTranslation}
            summary={chapter.summary}
            hasDraft={hasDraft}
            canApprove={canApprove}
            busy={busy}
            onReopen={() => void run('reopen', () => chaptersApi.reopenChapter(slug, number))}
            onDelete={() => void removeChapter()}
          />
        </>
      }
      rail={<ChapterToolRail ctx={ctx} requested={panelParam} onOpen={openPanel} />}
    />
  )
}
