import { useRef, useState, type FormEvent } from 'react'
import type { Project } from './api'
import { projectsApi, type BookInfo } from './projectsApi'
import { useAction } from './useApi'
import { changes, useEdits } from './useEdits'
import { useUnsavedInput } from './useUnsavedInput'

export type BookInfoForm = ReturnType<typeof useBookInfoForm>

/**
 * The input of the book info form (`BookInfoCard`) with its guard. Called by the page, because the
 * accepted suggestions (`PrefillCard`) go into the same form. `onStored` runs after each change.
 */
export function useBookInfoForm(project: Project, onSaved: (p: Project) => void, onStored: () => void) {
  const { values: info, dirty, edit, discard, stored } = useEdits<BookInfo>(project.book)
  const form = useRef<HTMLFormElement>(null)
  const [saved, setSaved] = useState(false)
  const { run, attempt, busy, error } = useAction()

  async function storeInfo() {
    setSaved(false)
    onSaved(await projectsApi.updateProject(project.slug, { book: info }))
    stored(info)
    setSaved(true)
    onStored()
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(storeInfo), onDiscard: discard, form })

  function saveInfo(e: FormEvent) {
    e.preventDefault()
    void run(storeInfo)
  }

  const field = (key: keyof BookInfo) => ({
    value: (info[key] ?? '') as string | number,
    onChange: (e: { target: { value: string } }) =>
      edit({ [key]: key === 'copyright_year' ? (e.target.value ? Number(e.target.value) : null) : e.target.value }),
  })

  // Accepted suggestions go into the form without dropping unsaved edits of other fields
  function acceptSuggestions(updated: Project) {
    const accepted = Object.keys(changes(updated.book, project.book)) as (keyof BookInfo)[]
    onSaved(updated)
    if (accepted.length > 0) discard(...accepted)
    onStored()
  }

  return { form, field, saveInfo, acceptSuggestions, busy, error, saved: saved && !dirty }
}
