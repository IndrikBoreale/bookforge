import { createContext, useContext, type Dispatch, type ReactNode, type SetStateAction } from 'react'
import type { Project } from '../api'
import { chaptersApi, type ChapterDetail, type LogicIssue } from '../chaptersApi'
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
  busy: string | null
  dirtyContent: boolean
  check: ReturnType<typeof useChapterCheck>
  autopilotRunning: boolean
  setAutopilotRunning: (running: boolean) => void
  /** Saves unsaved plan fields and editor text; returns the saved text. */
  ensureSaved: () => Promise<string>
  reloadChapter: () => void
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
  onFixIssue: (issue: LogicIssue, choice?: string) => void
  onDismissIssue: (issue: LogicIssue) => void
}

export const ChapterContext = createContext<ChapterCtx | null>(null)

/** The chapter of the surrounding chapter view. */
export function useChapter(): ChapterCtx {
  const ctx = useContext(ChapterContext)
  if (!ctx) throw new Error('useChapter outside of ChapterView')
  return ctx
}

type SaveState = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  title: string
  brief: string
  beats: string
  content: string
  apply: (detail: ChapterDetail) => void
}

type Field = 'title' | 'brief' | 'beats' | 'content'

/** The backend trims the editor text, so only its outer whitespace does not count as a change. */
function isDirty(field: Field, value: string, chapter: ChapterDetail) {
  return field === 'content' ? value.trim() !== chapter.content.trim() : value !== chapter[field]
}

/** Plan fields or editor text differ from the loaded chapter. */
export function dirtyState({ chapter, title, brief, beats, content }: Omit<SaveState, 'slug' | 'number' | 'apply'>) {
  return {
    locked: chapter?.status === 'approved',
    dirtyMeta:
      !!chapter && (isDirty('title', title, chapter) || isDirty('brief', brief, chapter) || isDirty('beats', beats, chapter)),
    dirtyContent: !!chapter && isDirty('content', content, chapter),
  }
}

/** The plan (title, notes, scene plan) is fixed once approved. Translations have no plan step. */
export function isPlanEditable(chapter: ChapterDetail, isTranslation: boolean) {
  return isTranslation ? chapter.status !== 'approved' : chapter.status === 'planned'
}

/**
 * State update of one field when the chapter arrives again: unsaved input (compared with the
 * chapter loaded `before`) stays, everything else shows the server's state. Input that `next` no
 * longer lets the author save (approved text, fixed plan) gives way: it would only look stored,
 * and `ensureSaved` would fail on it. Editor text that differs from `next` only in outer
 * whitespace stays too, so a space typed at the end survives a second load. It still counts as
 * unchanged, so it never hides a text that is really new (translation, autopilot).
 */
export function keepUnsaved(field: Field, before: ChapterDetail | null, next: ChapterDetail, isTranslation: boolean) {
  const editable = field === 'content' ? next.status !== 'approved' : isPlanEditable(next, isTranslation)
  return (value: string) => {
    if (!before || !editable) return next[field]
    if (field === 'content' && !isDirty(field, value, next)) return value
    return isDirty(field, value, before) && isDirty(field, value, next) ? value : next[field]
  }
}

/**
 * The one "save if dirty" of the chapter view, called before every action that reads the
 * saved chapter (draft, fix, expand, check, craft, autopilot, approve, ...). Skips when
 * nothing is dirty or the chapter is approved (locked); returns the editor text as saved.
 */
export function ensureSaved(state: SaveState): () => Promise<string> {
  const { slug, number, chapter, title, brief, beats, content, apply } = state
  const { locked, dirtyMeta, dirtyContent } = dirtyState(state)
  return async () => {
    if (!chapter || locked) return content
    if (dirtyMeta) apply(await chaptersApi.updateChapter(slug, number, { title, brief, beats }))
    if (!dirtyContent) return content
    const saved = await chaptersApi.saveChapterContent(slug, number, content)
    apply(saved)
    return saved.content
  }
}
