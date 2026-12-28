import { ScrollText } from 'lucide-react'
import { type ChapterPanel, key } from '../chapterPanel'

/** The approved scene plan. It opens above the text (`ChapterPlanCard`), beside any other tool. */
export const panel: ChapterPanel = {
  id: 'plan',
  order: 0,
  icon: ScrollText,
  place: 'above',
  titleKey: key('workspace.rail.plan'),
  when: (c) => !c.isTranslation && c.chapter.status !== 'planned',
  commands: [
    {
      id: 'plan',
      labelKey: 'workspace.plan.action',
      descKey: 'workspace.plan.tip',
      when: (p, c) => !p.translation_of && !!c && c.status !== 'planned',
    },
  ],
}
