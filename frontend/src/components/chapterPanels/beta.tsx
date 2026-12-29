import { Users } from 'lucide-react'
import BetaChapterPanel from '../BetaChapterPanel'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'beta',
  order: 60,
  place: 'more',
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
      onAdded={() => void c.reloadChapter()}
    />
  ),
}
