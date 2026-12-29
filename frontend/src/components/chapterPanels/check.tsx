import { ListChecks } from 'lucide-react'
import ChapterCheckSection from '../ChapterCheckSection'
import ChapterIssues from '../ChapterIssues'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'check',
  order: 10,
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
          locked={c.locked}
          onFix={c.onFixIssue}
          decision={c.decision}
          onDismiss={c.onDismissIssue}
          onFixed={(asked) => c.reloadChapter({ asked })}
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
          approving={c.approving}
          check={c.check}
          onShow={c.showInEditor}
          dirty={c.dirtyContent}
          onFixed={(asked) => c.reloadChapter({ asked })}
        />
      )}
    </>
  ),
}
