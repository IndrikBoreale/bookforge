import { useEffect, useRef } from 'react'
import type { ChapterDetail, LogicIssue } from '../chaptersApi'

type Options = {
  chapter: ChapterDetail | null
  /** Issue id from `?fix=`. */
  fixParam: number | null
  /** `?expand=1`, from the drift table of the whole-book review. */
  expandParam: boolean
  fixIssue: (issue: LogicIssue) => Promise<void>
  expand: () => Promise<void>
}

/** Starts the fix or the expansion a link asks for, once the chapter is loaded. */
export function useLinkedAction({ chapter, fixParam, expandParam, fixIssue, expand }: Options) {
  const fixStarted = useRef(false)
  const expandStarted = useRef(false)

  useEffect(() => {
    if (!chapter || !fixParam || fixStarted.current) return
    const issue = chapter.issues.find((i) => i.id === fixParam)
    if (!issue || chapter.version_count === 0) return
    fixStarted.current = true
    if (chapter.running) return // The page was reloaded: it joins what runs
    document.getElementById(`issue-${issue.id}`)?.scrollIntoView({ block: 'center' })
    void fixIssue(issue)
    // fixIssue only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, fixParam])

  useEffect(() => {
    if (!chapter || !expandParam || expandStarted.current || chapter.version_count === 0) return
    expandStarted.current = true
    if (chapter.running) return
    void expand()
    // expand only depends on the loaded chapter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chapter, expandParam])
}
