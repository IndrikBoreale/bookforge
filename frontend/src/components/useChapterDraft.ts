import { useCallback, useRef, useState } from 'react'
import { chaptersApi, type ChapterDetail } from '../chaptersApi'
import { changes } from '../useEdits'
import { isPlanEditable } from './chapterContext'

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
function dirtyState({ chapter, title, brief, beats, content }: Omit<SaveState, 'slug' | 'number' | 'apply'>) {
  return {
    locked: chapter?.status === 'approved',
    dirtyMeta:
      !!chapter && (isDirty('title', title, chapter) || isDirty('brief', brief, chapter) || isDirty('beats', beats, chapter)),
    dirtyContent: !!chapter && isDirty('content', content, chapter),
  }
}

/** Title, notes and scene plan as far as they were changed here: the others may be newer in the backend. */
const changedPlan = ({ chapter, title, brief, beats }: Pick<SaveState, 'chapter' | Exclude<Field, 'content'>>) =>
  changes({ title, brief, beats }, chapter ?? {})

/**
 * State update of one field when the chapter arrives again: unsaved input (compared with the
 * chapter loaded `before`) stays, everything else shows the server's state. Input that `next` no
 * longer lets the author save (approved text, fixed plan) gives way: it would only look stored,
 * and `ensureSaved` would fail on it. A chapter that was accepted before and still is changes nothing
 * about that: what `showAccepted` kept stays. Editor text that differs from `next` only in outer
 * whitespace stays too, so a space typed at the end survives a second load. It still counts as
 * unchanged, so it never hides a text that is really new (translation, autopilot).
 */
function keepUnsaved(field: Field, before: ChapterDetail | null, next: ChapterDetail, isTranslation: boolean) {
  const editable = field === 'content' ? next.status !== 'approved' : isPlanEditable(next, isTranslation)
  const stillAccepted = before?.status === 'approved' && next.status === 'approved'
  return (value: string) => {
    if (!before || !(editable || stillAccepted)) return next[field]
    if (field === 'content' && !isDirty(field, value, next)) return value
    return isDirty(field, value, before) && isDirty(field, value, next) ? value : next[field]
  }
}

/**
 * The one "save if dirty" of the chapter view, called before every action that reads the
 * saved chapter (draft, fix, expand, check, craft, autopilot, approve, ...). Skips when
 * nothing is dirty or the chapter is approved (locked); returns the editor text as saved.
 */
function saveIfDirty(state: SaveState): () => Promise<string> {
  const { slug, number, chapter, content, apply } = state
  const { locked, dirtyMeta, dirtyContent } = dirtyState(state)
  return async () => {
    if (!chapter || locked) return content
    if (dirtyMeta) apply(await chaptersApi.updateChapter(slug, number, changedPlan(state)))
    if (!dirtyContent) return content
    const saved = await chaptersApi.saveChapterContent(slug, number, content)
    apply(saved)
    return saved.content
  }
}

/**
 * The editing state of the chapter view: the loaded chapter, its editable fields, whether they are
 * unsaved, and saving them. It has no effects: the view loads the chapter and passes it to `apply`.
 */
export function useChapterDraft(slug: string, number: number, isTranslation: boolean) {
  const [chapter, setChapter] = useState<ChapterDetail | null>(null)
  // The same chapter for `apply`, which also runs from actions started several renders ago
  const loadedRef = useRef<ChapterDetail | null>(null)
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [beats, setBeats] = useState('')
  const [content, setContent] = useState('')

  const showChapter = useCallback((detail: ChapterDetail) => {
    loadedRef.current = detail
    setChapter(detail)
  }, [])

  // Unsaved input stays; `replaceText` is for a new text that already contains it (draft, passage)
  const apply = useCallback(
    (detail: ChapterDetail, replaceText = false) => {
      const before = loadedRef.current
      showChapter(detail)
      setTitle(keepUnsaved('title', before, detail, isTranslation))
      setBrief(keepUnsaved('brief', before, detail, isTranslation))
      setBeats(keepUnsaved('beats', before, detail, isTranslation))
      setContent(replaceText ? detail.content : keepUnsaved('content', before, detail, isTranslation))
    },
    [isTranslation, showChapter],
  )

  /** Shows a chapter accepted without what is unsaved here: that stays although it cannot be saved now,
   * and the other fields follow. A field left behind would count as changed here once it is open again. */
  const showAccepted = useCallback(
    (detail: ChapterDetail) => {
      const before = loadedRef.current
      showChapter(detail)
      const follow = (field: Field) => (value: string) => (before && isDirty(field, value, before) ? value : detail[field])
      setTitle(follow('title'))
      setBrief(follow('brief'))
      setBeats(follow('beats'))
      setContent(follow('content'))
    },
    [showChapter],
  )

  /** Back to the chapter as it was loaded last. */
  const discard = () => {
    const saved = loadedRef.current
    if (!saved) return
    setTitle(saved.title)
    setBrief(saved.brief)
    setBeats(saved.beats)
    setContent(saved.content)
  }

  const { locked, dirtyMeta, dirtyContent } = dirtyState({ chapter, title, brief, beats, content })
  const ensureSaved = () => saveIfDirty({ slug, number, chapter, title, brief, beats, content, apply })()

  return {
    chapter,
    title,
    setTitle,
    brief,
    setBrief,
    beats,
    setBeats,
    content,
    setContent,
    /** Shows a chapter without touching the fields. */
    showChapter,
    /** The chapter shown last, also right after an answer, before React has rendered it. */
    loaded: useCallback(() => loadedRef.current, []),
    apply,
    showAccepted,
    discard,
    /** `apply` would drop unsaved title, notes or scene plan: the plan is fixed by now. */
    dropsPlan: (next: ChapterDetail) => dirtyMeta && next.status !== 'approved' && !isPlanEditable(next, isTranslation),
    locked,
    dirtyMeta,
    dirtyContent,
    changedPlan: () => changedPlan({ chapter, title, brief, beats }),
    ensureSaved,
  }
}
