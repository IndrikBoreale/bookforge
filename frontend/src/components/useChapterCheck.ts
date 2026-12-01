import { useState } from 'react'
import { chaptersApi, type ChapterDetail } from '../chaptersApi'
import { checksApi, type CheckReport, type Issue } from '../checksApi'

type Options = {
  slug: string
  number: number
  chapter: ChapterDetail | null
  content: string
  setContent: (content: string) => void
  locked: boolean
  apply: (detail: ChapterDetail) => void
  setBusy: (label: string | null) => void
  /** Called after a successful check: the chapter status changes to auto_checked (M3.1) */
  onChecked?: () => void
}

/** State and actions of the chapter check (M4): run, apply fixes, ignore, add to dictionary. */
export function useChapterCheck({ slug, number, chapter, content, setContent, locked, apply, setBusy, onChecked }: Options) {
  const [report, setReport] = useState<CheckReport | null>(null)
  const [checkedContent, setCheckedContent] = useState<string | null>(null)
  const [checkError, setCheckError] = useState<unknown>(null)

  async function runCheck() {
    setCheckError(null)
    setBusy('check')
    try {
      let current = content
      if (chapter && current.trim() !== chapter.content.trim() && !locked) {
        const saved = await chaptersApi.saveChapterContent(slug, number, current)
        apply(saved)
        current = saved.content
      }
      setReport(await checksApi.checkChapter(slug, number))
      setCheckedContent(current)
      onChecked?.()
    } catch (err) {
      setCheckError(err)
    } finally {
      setBusy(null)
    }
  }

  function applyReplacement(issue: Issue, replacement: string) {
    const next = content.slice(0, issue.offset) + replacement + content.slice(issue.offset + issue.length)
    const delta = replacement.length - issue.length
    setContent(next)
    setCheckedContent(next)
    setReport((r) =>
      r && {
        ...r,
        issues: r.issues
          .filter((i) => i !== issue)
          .map((i) => (i.offset > issue.offset ? { ...i, offset: i.offset + delta } : i)),
        counts: { ...r.counts, [issue.kind]: (r.counts[issue.kind] ?? 1) - 1 },
      },
    )
  }

  function dropIssues(match: (i: Issue) => boolean) {
    setReport((r) => {
      if (!r) return r
      const issues = r.issues.filter((i) => !match(i))
      const counts: CheckReport['counts'] = {}
      for (const i of issues) counts[i.kind] = (counts[i.kind] ?? 0) + 1
      return { ...r, issues, counts }
    })
  }

  async function ignoreIssue(issue: Issue) {
    try {
      await checksApi.ignoreIssue(slug, issue.rule_id, issue.text)
      const key = issue.text.trim().toLowerCase()
      dropIssues((i) => i.rule_id === issue.rule_id && i.text.trim().toLowerCase() === key)
    } catch (err) {
      setCheckError(err)
    }
  }

  async function addWord(issue: Issue) {
    try {
      await checksApi.addDictionaryWord(slug, issue.text)
      const key = issue.text.toLowerCase()
      dropIssues((i) => (i.kind === 'spelling' || i.kind === 'name') && i.text.toLowerCase() === key)
    } catch (err) {
      setCheckError(err)
    }
  }

  const stale = report !== null && checkedContent !== null && content !== checkedContent

  return { report, setReport, checkError, stale, runCheck, applyReplacement, ignoreIssue, addWord }
}
