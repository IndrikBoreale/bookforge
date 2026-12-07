import type { ReactNode } from 'react'
import '../styles/chapterWorkspace.css'

type Props = {
  steps: ReactNode
  plan: ReactNode
  editor: ReactNode
  footer: ReactNode
  rail: ReactNode
}

/** Layout of the chapter view: step bar on top, editor column (plan card, editor, closing card) and the tool rail on the right. */
export default function ChapterWorkspace({ steps, plan, editor, footer, rail }: Props) {
  return (
    <div className="chapter-workspace">
      {steps}
      <div className="chapter-workspace-grid">
        <div className="stack chapter-workspace-main">
          {plan}
          {editor}
          {footer}
        </div>
        {rail}
      </div>
    </div>
  )
}
