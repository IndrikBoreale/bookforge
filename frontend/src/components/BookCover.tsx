import { useState } from 'react'
import type { Project } from '../api'
import { coverColor, initials } from '../cover'
import { coverUrl } from '../coversApi'
import '../styles/covers.css'

/**
 * The cover of a book, always the whole picture; without one (or if it cannot be loaded) a coloured
 * placeholder with the title. `mini` is the sidebar size with initials only. Without `alt` it is
 * decoration: the title stands next to it.
 */
export default function BookCover({ project, size, alt = '' }: { project: Project; size?: 'mini' | 'large'; alt?: string }) {
  const [failed, setFailed] = useState<string | null>(null)
  const url = coverUrl(project)
  const className = `book-cover ${size ?? ''}`
  if (project.cover && failed !== url)
    return (
      <span className={className}>
        <img src={url} alt={alt} onError={() => setFailed(url)} />
      </span>
    )
  return (
    <span className={className} aria-hidden>
      <span className="cover-placeholder" style={{ background: coverColor(project.slug) }} lang={project.language}>
        <span>{size === 'mini' ? initials(project.title) : project.title}</span>
      </span>
    </span>
  )
}
