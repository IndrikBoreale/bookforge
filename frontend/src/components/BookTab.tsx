import { BookCheck } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import type { Project } from '../api'
import type { ProjectTab } from '../projectTab'
import BookReviewSection from './BookReviewSection'
import CraftBatchSection from './CraftBatchSection'
import EditorImportCard from './EditorImportCard'
import FixQueue from './FixQueue'

export default function BookTab({ project }: { project: Project }) {
  const slug = project.slug
  // Counts whole-book reviews, so the fix queue reloads after each one
  const [reviews, setReviews] = useState(0)
  return (
    <div className="stack">
      <BookReviewSection slug={slug} onReviewed={() => setReviews((n) => n + 1)} />
      <CraftBatchSection slug={slug} />
      {!project.translation_of && <FixQueue slug={slug} refreshKey={reviews} />}
      <EditorImportCard slug={slug} />
    </div>
  )
}

/** Parts that had an address on this page before they got a page of their own (M33). */
const MOVED: Record<string, string> = { '#export': 'export', '#cover': 'book-info' }

function BookRoute({ project }: { project: Project }) {
  const { pathname, search, hash } = useLocation()
  const page = MOVED[hash]
  // From the address, not the project: that one may still be the previous one while the next one loads
  if (page) return <Navigate to={{ pathname: pathname.replace(/book\/?$/, page), search, hash }} replace />
  return <BookTab project={project} />
}

export const tab: ProjectTab = {
  path: 'book',
  labelKey: 'tabs.book',
  descKey: 'tabDesc.book',
  order: 80,
  area: 'check',
  icon: BookCheck,
  render: ({ project }) => <BookRoute project={project} />,
}
