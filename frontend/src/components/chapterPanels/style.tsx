import { Fingerprint } from 'lucide-react'
import StylePanel from '../StylePanel'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'style',
  order: 70,
  place: 'more',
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
      frozen={c.approving}
      dirty={c.dirtyContent}
      onShow={c.showInEditor}
      onReplace={(original, replacement) => c.setContent((text) => text.replace(original, replacement))}
    />
  ),
}
