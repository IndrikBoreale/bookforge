import { useState } from 'react'
import type { Project } from './api'
import { coverChanged } from './cover'
import { coversApi } from './coversApi'
import { useAction, useApiData } from './useApi'

/** What is known about a book's cover, and how to replace or remove it (Book info and overview). */
export function useCover(project: Project, onSaved: (p: Project) => void) {
  const { slug, cover } = project
  const { run, busy, busyKey, error } = useAction<'upload' | 'remove'>()
  const [uploaded, setUploaded] = useState(false)
  const loaded = useApiData(async () => ({ cover, info: cover ? await coversApi.info(slug) : null }), [slug, cover])

  async function change(action: () => Promise<Project>, key: 'upload' | 'remove') {
    const saved = await run(action, key)
    if (!saved) return
    onSaved(saved)
    coverChanged()
    setUploaded(key === 'upload')
  }

  return {
    // Not the size of the picture before
    info: loaded.data?.cover === cover ? loaded.data.info : null,
    upload: (file: File) => change(() => coversApi.upload(slug, file), 'upload'),
    remove: () => change(() => coversApi.remove(slug), 'remove'),
    busy,
    uploading: busyKey === 'upload',
    /** A picture was uploaded since the page is open. */
    uploaded,
    error: [error, loaded.error],
  }
}
