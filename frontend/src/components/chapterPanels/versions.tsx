import { History } from 'lucide-react'
import ChapterVersions from '../ChapterVersions'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'versions',
  order: 80,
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
      frozen={c.approving}
      onRestore={c.setContent}
      onError={c.setError}
    />
  ),
}
