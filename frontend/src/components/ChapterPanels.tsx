import { Fragment, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import AutopilotPanel from './AutopilotPanel'
import BetaChapterPanel from './BetaChapterPanel'
import ChapterCheckSection from './ChapterCheckSection'
import CraftPanel from './CraftPanel'
import StylePanel from './StylePanel'
import { ChapterContext, type ChapterCtx } from './chapterContext'
import Collapsible from './ui/Collapsible'

/**
 * A panel below the chapter editor. With `titleKey` it is a collapsible section (`id` keeps
 * its open state). A new chapter panel only adds an entry to `PANELS`; panels read anything
 * else from `useChapter()`.
 */
type ChapterPanel = {
  id: string
  titleKey?: string
  when: (ctx: ChapterCtx) => boolean
  render: (ctx: ChapterCtx) => ReactNode
}

/** Panels in display order. */
const PANELS: ChapterPanel[] = [
  {
    id: 'autopilot',
    titleKey: 'autopilot.heading',
    when: (c) => !c.locked && !c.isTranslation && c.chapter.status !== 'planned',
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
    id: 'check',
    when: (c) => c.hasDraft,
    render: (c) => (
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
    ),
  },
  {
    id: 'craft',
    titleKey: 'craft.heading',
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
    titleKey: 'styleModel.panel',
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
]

/** The chapter panels that apply to the current chapter; none while a text streams into the editor. */
export default function ChapterPanels({ ctx }: { ctx: ChapterCtx }) {
  const { t } = useTranslation()
  if (ctx.streaming) return null
  return (
    <ChapterContext value={ctx}>
      {PANELS.filter((panel) => panel.when(ctx)).map((panel) =>
        panel.titleKey ? (
          <Collapsible key={panel.id} id={panel.id} title={t(panel.titleKey)}>
            {panel.render(ctx)}
          </Collapsible>
        ) : (
          <Fragment key={panel.id}>{panel.render(ctx)}</Fragment>
        ),
      )}
    </ChapterContext>
  )
}
