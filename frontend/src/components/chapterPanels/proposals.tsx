import { BookPlus } from 'lucide-react'
import { bibleApi } from '../../bibleApi'
import { chaptersApi } from '../../chaptersApi'
import ChapterProposals from '../ChapterProposals'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'proposals',
  order: 80,
  place: 'more',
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
      onExtract={() => void c.run('extract', () => chaptersApi.extractEntities(c.slug, c.number).then(() => c.reloadChapter({ tools: true })))}
      onConfirm={(id) =>
        void c.run('entity', async () => {
          await bibleApi.updateEntity(c.slug, id, { status: 'confirmed' })
          await c.reloadChapter({ tools: true })
        })
      }
      onReject={(id) =>
        void c.run('entity', async () => {
          await bibleApi.deleteEntity(c.slug, id)
          await c.reloadChapter({ tools: true })
        })
      }
    />
  ),
}
