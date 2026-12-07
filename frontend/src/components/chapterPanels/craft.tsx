import { Feather } from 'lucide-react'
import CraftPanel from '../CraftPanel'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'craft',
  order: 40,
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
}
