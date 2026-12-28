import { Download } from 'lucide-react'
import type { Project } from '../api'
import { bookApi } from '../bookApi'
import type { ProjectTab } from '../projectTab'
import { useApiData } from '../useApi'
import AudiobookCard from './AudiobookCard'
import BookFinishedCard from './BookFinishedCard'
import EnglishEditionCard from './EnglishEditionCard'
import ExportCard from './ExportCard'
import PrintCard from './PrintCard'

/** The book as a file. The preflight is loaded whenever the page opens: other pages change the book. */
export default function ExportTab({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const slug = project.slug
  const { data: preflight, error } = useApiData(() => bookApi.getPreflight(slug), [slug])
  return (
    <div className="stack">
      <BookFinishedCard project={project} onSaved={onSaved} />
      <ExportCard slug={slug} preflight={preflight} preflightError={error} />
      <PrintCard project={project} onSaved={onSaved} ready={!!preflight?.ok} />
      <AudiobookCard slug={slug} />
      <EnglishEditionCard project={project} />
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'export',
  labelKey: 'tabs.export',
  descKey: 'tabDesc.export',
  order: 95,
  area: 'publish',
  icon: Download,
  commands: [{ id: 'export', labelKey: 'book.exportAction', descKey: 'book.exportIntro', target: 'export#export' }],
  render: ({ project, setProject }) => <ExportTab project={project} onSaved={setProject} />,
}
