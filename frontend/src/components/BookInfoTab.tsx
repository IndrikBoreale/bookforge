import { Image, IdCard } from 'lucide-react'
import type { Project } from '../api'
import type { ProjectTab } from '../projectTab'
import { useBookInfoForm } from '../useBookInfoForm'
import AppendixCard from './AppendixCard'
import BookInfoCard from './BookInfoCard'
import ContentNotesCard from './ContentNotesCard'
import CoverCard from './CoverCard'
import PrefillCard from './PrefillCard'

/** What the finished book says about itself: details, cover, content notes and appendices. */
export default function BookInfoTab({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const slug = project.slug
  const info = useBookInfoForm(project, onSaved)
  return (
    <div className="stack">
      {!project.translation_of && <PrefillCard project={project} onAccepted={info.acceptSuggestions} />}
      <BookInfoCard info={info} />
      <CoverCard project={project} onSaved={onSaved} />
      <ContentNotesCard slug={slug} />
      <AppendixCard slug={slug} />
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'book-info',
  labelKey: 'tabs.bookInfo',
  descKey: 'tabDesc.bookInfo',
  order: 90,
  area: 'publish',
  icon: IdCard,
  commands: [{ id: 'cover', labelKey: 'covers.action', descKey: 'covers.actionDesc', icon: Image, target: 'book-info#cover' }],
  render: ({ project, setProject }) => <BookInfoTab project={project} onSaved={setProject} />,
}
