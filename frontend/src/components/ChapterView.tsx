import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { ApiError, type Project } from '../api'
import { chaptersApi, type ContextPart } from '../chaptersApi'
import { countWords } from '../countWords'
import { outlineApi } from '../outlineApi'
import { translationApi } from '../translationApi'
import { isShared } from '../variantsApi'
import { useApiData } from '../useApi'
import { ask } from '../useLoss'
import { useUnsaved, useUnsavedInput } from '../useUnsavedInput'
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
import { useLinkedAction } from './useLinkedAction'
import { useChapterLock } from './lockingRequests'
import { useScenePlan } from './useScenePlan'
import { isPlanEditable, type ChapterCtx } from './chapterContext'
import UnfinishedText from './UnfinishedText'

type Props = { project: Project; number: number }

export default function ChapterView({ project, number }: Props) {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const fixParam = Number(searchParams.get('fix')) || null
  const expandParam = searchParams.get('expand') === '1'
  const slug = project.slug
  const isTranslation = !!project.translation_of
  const { data: source } = useApiData(
    () => (isTranslation ? translationApi.sourceText(slug, number).catch(() => null) : Promise.resolve(null)),
    [isTranslation, slug, number],
  )
  const { chapter, title, setTitle, brief, setBrief, beats, setBeats, content, setContent, showChapter, loaded, apply, showAccepted, discard, dropsPlan, locked, dirtyMeta, dirtyContent, changedPlan, ensureSaved: saveDraft } =
    useChapterDraft(slug, number, isTranslation)
  const [feedback, setFeedback] = useState('')
  const [ownBusy, setBusy] = useState<string | null>(null)
  // Running requests that store or replace the text without `busy` (`track`), and a passage
  const [requests, setRequests] = useState({ all: 0, locking: 0 })
  const [passageBusy, setPassageBusy] = useState(false)
  const [passageActive, setPassageActive] = useState(false)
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
  // Opened again, an accepted chapter keeps its approved plan: input in it from before cannot be saved
  const losesPlan = locked && dirtyMeta && !isTranslation
  const confirmReopen = () => ask(losesPlan ? t('leave.replacesPlan') : '')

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

  const unsaved = useUnsaved()
  // Something runs that stores or replaces the input
  const working = ownBusy !== null || requests.all > 0 || passageBusy || autopilotRunning

  // Also a request of an earlier view of this chapter (the author left and came back) or of another page
  // keeps this one busy. Its outcome belongs here too; the reload follows a first load that may still be under way.
  const { lockingRequest, pollError, refresh, outdated } = useChapterLock({
    slug,
    number,
    chapter,
    busy: ownBusy !== null,
    working,
    dirty: dirtyMeta || dirtyContent,
    apply,
    showChapter,
    showAccepted,
    loaded,
    dropsPlan,
    holdsInput: () => passageActive || unsaved((input) => !!input.temporary),
    setError,
    onEnd: (result, failure) => {
      if (ownBusy !== null) return
      if (result) apply(result)
      else setError(failure)
      void reloadChapter()
    },
    onNotCompleted: (request) => setNotice(t(`chapter.notCompleted.${request}`)),
  })
  const { streamText, started, progress, decision, run, saveMeta, write, stop, fixIssue, expand, dismissIssue, generateBeats, approvePlan, reopenPlan, retranslateChapter, approve, removeChapter } =
    useChapterActions({
      slug,
      number,
      chapter,
      beats,
      changedPlan,
      feedback,
      setFeedback,
      dirty: dirtyMeta || dirtyContent,
      acceptedLoss: locked && (losesPlan || dirtyContent) ? t('leave.replacesAccepted') : '',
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

  useLinkedAction({ chapter, fixParam, expandParam, fixIssue, expand })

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

  useUnsavedInput({
    // The author has confirmed that a deleted chapter goes with its input
    dirty: (dirtyMeta || dirtyContent) && ownBusy !== 'delete',
    busy: working || lockingRequest !== null,
    onSave: saveToLeave,
    onDiscard: discard,
  })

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
  const plan = useScenePlan({
    approved: !!chapter && !isTranslation && chapter.status !== 'planned',
    requested: panelParam === 'plan',
    dirtyMeta,
    onClose: () => openPanel(null),
  })

  if (!chapter) return <ErrorMessage error={error} />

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

  // Live counter only; the Expand button uses the saved count the backend checks
  const words = countWords(streamText ?? content)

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
    writing: started,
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
    decision,
    confirmReopen,
    onFixIssue: (issue, choice) => void fixIssue(issue, choice),
    onDismissIssue: (issue) => void dismissIssue(issue),
  }

  return (
    <ChapterWorkspace
      outdated={outdated}
      steps={
        <ChapterSteps
          slug={slug}
          status={chapter.status}
          isTranslation={isTranslation}
          hasDraft={hasDraft}
          busy={busy}
          autopilotRunning={autopilotRunning}
          words={words}
          target={target}
          planReady={!!(brief.trim() || beats.trim())}
          onApprovePlan={() => void approvePlan()}
          onWrite={() => {
            if (isTranslation) return void retranslateChapter()
            void write(false, exclude, context ? (loss) => confirmBudget(context.estimate, loss) : undefined)
          }}
          onCheck={() => {
            openPanel('check')
            void check.runCheck()
          }}
          onApprove={() => void approve()}
        />
      }
      plan={
        <ChapterPlanCard number={number} title={chapter.title} isTranslation={isTranslation} plan={plan}>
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
            onGenerateBeats={() => void generateBeats()}
            onReopenPlan={() => void reopenPlan()}
          />
          {!isTranslation && !locked && !hasDraft && <ClarifyCard slug={slug} number={number} locked={busy === 'draft' || textLocked || autopilotRunning} onState={plan.setQuestions} />}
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
          words={words}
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
          passageActive={passageActive}
          setPassageActive={setPassageActive}
        />
      }
      footer={
        <ChapterApproval
          locked={locked}
          shared={isShared(project, number)}
          isTranslation={isTranslation}
          summary={chapter.summary}
          hasDraft={hasDraft}
          canApprove={canApprove}
          busy={busy}
          onReopen={() => {
            if (confirmReopen()) void run('reopen', () => chaptersApi.reopenChapter(slug, number))
          }}
          onDelete={() => void removeChapter()}
        />
      }
      rail={<ChapterToolRail ctx={ctx} plan={plan} requested={panelParam} onOpen={openPanel} />}
    />
  )
}
