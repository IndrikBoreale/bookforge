import { Bot } from 'lucide-react'
import AutopilotPanel from '../AutopilotPanel'
import { type ChapterPanel, key } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'autopilot',
  order: 50,
  place: 'more',
  icon: Bot,
  titleKey: key('autopilot.heading'),
  tipKey: key('autopilot.tip'),
  keep: true,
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
      versions={c.chapter.version_count}
      ensureSaved={c.ensureSaved}
      track={c.track}
      onRunningChange={c.setAutopilotRunning}
      onFinished={() => void c.track(() => c.reloadChapter(), true)}
      onShow={c.showInEditor}
    />
  ),
}
