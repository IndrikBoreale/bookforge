import { useState } from 'react'
import { useRememberedOpen } from '../useRememberedOpen'
import type { QuestionState } from './ClarifyCard'

/** Id of the plan above the text and of its entry in the tool rail. */
export const PLAN = 'chapter-plan'
export const PLAN_ENTRY = 'chapter-plan-entry'

type Options = {
  /** The plan is fixed: from now on it opens from the tool rail. Never for a translation, which has none. */
  approved: boolean
  /** `?panel=plan` */
  requested: boolean
  /** The author closed it: the address must not ask for it any longer. */
  onClose: () => void
}

/** The approved scene plan, which opens above the text next to any tool. Input or an error in it keeps
 * it open when the plan is approved, and an error opens it. */
export function useScenePlan({ approved, requested, onClose }: Options) {
  const [unsaved, setUnsaved] = useState(false)
  const [questions, setQuestions] = useState<QuestionState>({ open: 0, failed: false })
  const [open, remember] = useRememberedOpen('scene-plan', [requested, approved && unsaved, approved && questions.failed])
  const toggle = (next: boolean) => {
    remember(next)
    if (!next && requested) onClose()
  }
  return { approved, open, requested, unsaved, questions: questions.open, toggle, setUnsaved, setQuestions }
}

export type ScenePlan = ReturnType<typeof useScenePlan>
