import { MessageSquareText } from 'lucide-react'
import ChapterRevise from '../ChapterRevise'
import { type ChapterPanel } from '../chapterPanel'

export const panel: ChapterPanel = {
  id: 'revise',
  order: 20,
  icon: MessageSquareText,
  titleKey: (c) => (c.isTranslation ? 'translation.retranslate' : 'chapter.revise'),
  tipKey: (c) => (c.isTranslation ? 'translation.retranslateTip' : 'chapter.reviseTip'),
  unsaved: (c) => !!c.feedback.trim(),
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
}
