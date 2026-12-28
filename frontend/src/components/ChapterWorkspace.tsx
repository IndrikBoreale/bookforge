import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import '../styles/chapterWorkspace.css'

type Props = {
  /** The chapter was changed elsewhere, and this page still shows the old state to keep its input. */
  outdated: boolean
  steps: ReactNode
  plan: ReactNode
  editor: ReactNode
  footer: ReactNode
  rail: ReactNode
}

/** Layout of the chapter view: step bar on top, editor column (plan card, editor, closing card) and the tool rail on the right. */
export default function ChapterWorkspace({ outdated, steps, plan, editor, footer, rail }: Props) {
  const { t } = useTranslation()
  return (
    <div className="chapter-workspace">
      {steps}
      {outdated && <p className="hint warn chapter-outdated" role="alert">{t('chapter.outdated')}</p>}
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
