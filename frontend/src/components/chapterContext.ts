import { createContext, useContext, type Dispatch, type ReactNode, type SetStateAction } from 'react'
import type { Project } from '../api'
import type { ChapterDetail, LogicIssue } from '../chaptersApi'
import type { useChapterCheck } from './useChapterCheck'

/** What the chapter view shares with its rail panels (`ChapterPanels.tsx`). */
export type ChapterCtx = {
  project: Project
  slug: string
  number: number
  chapter: ChapterDetail
  content: string
  setContent: Dispatch<SetStateAction<string>>
  locked: boolean
  isTranslation: boolean
  hasDraft: boolean
  /** A draft, fix or expansion is streaming into the editor. */
  streaming: boolean
  /** The writing has begun for sure, so the tools that depend on the text start anew with it. */
  writing: boolean
  busy: string | null
  /** The approval of this chapter runs, or a request of `track` with `lockText`: nothing may change its text until it is done. */
  approving: boolean
  dirtyContent: boolean
  check: ReturnType<typeof useChapterCheck>
  autopilotRunning: boolean
  setAutopilotRunning: (running: boolean) => void
  /** Saves unsaved plan fields and editor text; returns the saved text. */
  ensureSaved: () => Promise<string>
  /** Shows the stored chapter and keeps unsaved input. `asked`: the author has agreed to lose plan input. */
  reloadChapter: (asked?: boolean) => Promise<void>
  /** Reports a request that stores or replaces the text: until it ends, leaving the chapter cannot
   * save. `lockText` also keeps the editor from changing, when newer input would undo the result. */
  track: <T>(request: () => Promise<T>, lockText?: boolean) => Promise<T>
  showInEditor: (offset: number, length: number) => void
  feedback: string
  setFeedback: Dispatch<SetStateAction<string>>
  /** Cost hint of a rewrite or retranslation (Revise panel). */
  rewriteHint: ReactNode
  /** Rewrites the chapter, with or without the feedback (Revise panel). */
  onRewrite: (withFeedback: boolean) => void
  onRetranslate: () => void
  /** Runs an action with the view's busy label; a returned chapter is applied. */
  run: (label: string, action: () => Promise<ChapterDetail | void>) => Promise<void>
  setError: (error: unknown) => void
  /** Issue id from `?fix=`, highlighted in the issue list. */
  fixParam: number | null
  /** Asks if an action that opens the accepted chapter again drops unsaved plan input; true: go on. */
  confirmReopen: () => boolean
  onFixIssue: (issue: LogicIssue, choice?: string) => void
  /** The decision a fix was started with, until it has worked out. */
  decision: { issue: number; choice: string } | null
  onDismissIssue: (issue: LogicIssue) => void
}

export const ChapterContext = createContext<ChapterCtx | null>(null)

/** The chapter of the surrounding chapter view. */
export function useChapter(): ChapterCtx {
  const ctx = useContext(ChapterContext)
  if (!ctx) throw new Error('useChapter outside of ChapterView')
  return ctx
}

/** Scope of the own decision for an issue (`useLoss`): the fix that uses it does not ask about it. */
export const decisionScope = (issueId: number) => `decision-${issueId}`

/** The plan (title, notes, scene plan) is fixed once approved. Translations have no plan step. */
export function isPlanEditable(chapter: ChapterDetail, isTranslation: boolean) {
  return isTranslation ? chapter.status !== 'approved' : chapter.status === 'planned'
}
