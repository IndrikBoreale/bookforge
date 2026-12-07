import type { ReactNode } from 'react'
import { BookPlus, Bot, Feather, Fingerprint, History, ListChecks, MessageSquareText, Users, type LucideIcon } from 'lucide-react'
import { bibleApi } from '../bibleApi'
import { chaptersApi } from '../chaptersApi'
import AutopilotPanel from './AutopilotPanel'
import BetaChapterPanel from './BetaChapterPanel'
import ChapterCheckSection from './ChapterCheckSection'
import ChapterIssues from './ChapterIssues'
import ChapterProposals from './ChapterProposals'
import ChapterRevise from './ChapterRevise'
import ChapterVersions from './ChapterVersions'
import CraftPanel from './CraftPanel'
import StylePanel from './StylePanel'
import type { ChapterCtx } from './chapterContext'
import type { PaletteCommand } from '../paletteCommand'

/**
 * A tab of the chapter's tool rail (`ChapterToolRail`). `id` is its `?panel=` value, `titleKey`
 * its label and panel heading, `tipKey` the info icon next to the heading, `badge` a count on
 * the tab. A new chapter tool only adds an entry to `PANELS`; panels read anything else from
 * `useChapter()`.
 */
export type ChapterPanel = {
  id: string
  icon: LucideIcon
  titleKey: (ctx: ChapterCtx) => string
  /** i18n key of a short explanation (info icon in the panel header) */
  tipKey?: (ctx: ChapterCtx) => string
  badge?: (ctx: ChapterCtx) => number
  when: (ctx: ChapterCtx) => boolean
  render: (ctx: ChapterCtx) => ReactNode
  /** Ctrl+K palette actions that open this panel while the chapter is open. */
  commands?: PaletteCommand[]
}

const key = (k: string) => () => k

/** Rail tabs in display order. */
export const PANELS: ChapterPanel[] = [
  {
    id: 'check',
    icon: ListChecks,
    titleKey: key('check.heading'),
    tipKey: key('check.tip'),
    badge: (c) => c.chapter.issues.length,
    when: (c) => c.hasDraft || c.chapter.issues.length + (c.chapter.fixed_issues ?? []).length > 0,
    commands: [{ id: 'check', labelKey: 'check.action', descKey: 'check.tip', when: (_, c) => !!c?.version_count }],
    render: (c) => (
      <>
        {c.chapter.issues.length + (c.chapter.fixed_issues ?? []).length > 0 && (
          <ChapterIssues
            slug={c.slug}
            issues={c.chapter.issues}
            fixedIssues={c.chapter.fixed_issues ?? []}
            fixParam={c.fixParam}
            busy={c.busy}
            hasDraft={c.hasDraft}
            dirty={c.dirtyContent}
            onFix={c.onFixIssue}
            onDismiss={c.onDismissIssue}
            onFixed={c.reloadChapter}
          />
        )}
        {c.hasDraft && (
          <ChapterCheckSection
            slug={c.slug}
            number={c.number}
            content={c.content}
            locked={c.locked}
            isTranslation={c.isTranslation}
            busy={c.busy}
            check={c.check}
            onShow={c.showInEditor}
            dirty={c.dirtyContent}
            onFixed={c.reloadChapter}
          />
        )}
      </>
    ),
  },
  {
    id: 'revise',
    icon: MessageSquareText,
    titleKey: (c) => (c.isTranslation ? 'translation.retranslate' : 'chapter.revise'),
    tipKey: (c) => (c.isTranslation ? 'translation.retranslateTip' : 'chapter.reviseTip'),
    when: (c) => !c.locked && c.hasDraft,
    render: (c) => (
      <ChapterRevise
        isTranslation={c.isTranslation}
        feedback={c.feedback}
        setFeedback={c.setFeedback}
        costHint={c.rewriteHint}
        busy={c.busy}
        autopilotRunning={c.autopilotRunning}
        onRetranslate={c.onRetranslate}
        onRewrite={c.onRewrite}
      />
    ),
  },
  {
    id: 'autopilot',
    icon: Bot,
    titleKey: key('autopilot.heading'),
    tipKey: key('autopilot.tip'),
    when: (c) => !c.locked && !c.isTranslation && c.chapter.status !== 'planned',
    commands: [
      {
        id: 'autopilot',
        labelKey: 'autopilot.action',
        descKey: 'autopilot.tip',
        when: (p, c) => !p.translation_of && !!c && c.status !== 'planned' && c.status !== 'approved',
      },
    ],
    render: (c) => (
      <AutopilotPanel
        slug={c.slug}
        number={c.number}
        hasDraft={c.hasDraft}
        ensureSaved={c.ensureSaved}
        onRunningChange={c.setAutopilotRunning}
        onFinished={c.reloadChapter}
        onShow={c.showInEditor}
      />
    ),
  },
  {
    id: 'craft',
    icon: Feather,
    titleKey: key('craft.heading'),
    tipKey: key('craft.tip'),
    when: (c) => c.hasDraft && !c.isTranslation,
    render: (c) => (
      <CraftPanel
        slug={c.slug}
        number={c.number}
        content={c.content}
        language={c.project.language}
        locked={c.locked}
        ensureSaved={c.ensureSaved}
        onShow={c.showInEditor}
        onUseFeedback={(text) => c.setFeedback((f) => (f.trim() ? `${f.trimEnd()}\n${text}` : text))}
      />
    ),
  },
  {
    id: 'beta',
    icon: Users,
    titleKey: key('betaReaders.chapter.heading'),
    tipKey: key('betaReaders.chapterTip'),
    when: (c) => c.hasDraft && !c.isTranslation,
    render: (c) => (
      <BetaChapterPanel
        // Reloads after a new version, so outdated reactions and fixed issues show
        key={c.chapter.version_count}
        slug={c.slug}
        number={c.number}
        onShow={c.showInEditor}
        onAdded={c.reloadChapter}
      />
    ),
  },
  {
    id: 'style',
    icon: Fingerprint,
    titleKey: key('styleModel.panel'),
    tipKey: key('styleModel.panelTip'),
    when: (c) => c.hasDraft,
    render: (c) => (
      <StylePanel
        slug={c.slug}
        language={c.project.language}
        genre={c.project.genre}
        number={c.number}
        content={c.content}
        locked={c.locked}
        dirty={c.dirtyContent}
        onShow={c.showInEditor}
        onReplace={(original, replacement) => c.setContent((text) => text.replace(original, replacement))}
      />
    ),
  },
  {
    id: 'proposals',
    icon: BookPlus,
    titleKey: key('chapter.proposals'),
    tipKey: key('chapter.proposalsTip'),
    badge: (c) => c.chapter.proposed_entities.length,
    when: (c) => c.hasDraft && !c.isTranslation,
    render: (c) => (
      <ChapterProposals
        chapter={c.chapter}
        locked={c.locked}
        busy={c.busy}
        onExtract={() => void c.run('extract', () => chaptersApi.extractEntities(c.slug, c.number))}
        onConfirm={(id) =>
          void c.run('entity', async () => {
            await bibleApi.updateEntity(c.slug, id, { status: 'confirmed' })
            return chaptersApi.getChapter(c.slug, c.number)
          })
        }
        onReject={(id) =>
          void c.run('entity', async () => {
            await bibleApi.deleteEntity(c.slug, id)
            return chaptersApi.getChapter(c.slug, c.number)
          })
        }
      />
    ),
  },
  {
    id: 'versions',
    icon: History,
    titleKey: key('chapter.versions'),
    tipKey: key('chapter.versionsTip'),
    when: (c) => c.chapter.versions.length > 0,
    render: (c) => (
      <ChapterVersions
        slug={c.slug}
        number={c.number}
        chapter={c.chapter}
        content={c.content}
        dirtyContent={c.dirtyContent}
        locked={c.locked}
        onRestore={c.setContent}
        onError={c.setError}
      />
    ),
  },
]

/** The rail tabs that apply to the current chapter. */
export const panelsFor = (ctx: ChapterCtx) => PANELS.filter((panel) => panel.when(ctx))
