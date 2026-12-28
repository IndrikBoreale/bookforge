import { BookCheck, Download, Image } from 'lucide-react'
import { useState } from 'react'
import type { Project } from '../api'
import { bookApi, type ExportFormat } from '../bookApi'
import { useAction, useApiData } from '../useApi'
import { useBookInfoForm } from '../useBookInfoForm'
import AppendixCard from './AppendixCard'
import AudiobookCard from './AudiobookCard'
import BookFinishedCard from './BookFinishedCard'
import BookInfoCard from './BookInfoCard'
import ContentNotesCard from './ContentNotesCard'
import BookReviewSection from './BookReviewSection'
import CoverCard from './CoverCard'
import CraftBatchSection from './CraftBatchSection'
import EditorImportCard from './EditorImportCard'
import EnglishEditionCard from './EnglishEditionCard'
import ExportCard from './ExportCard'
import FixQueue from './FixQueue'
import PrefillCard from './PrefillCard'
import PrintCard from './PrintCard'
import type { ProjectTab } from '../projectTab'

type Props = { project: Project; onSaved: (p: Project) => void }

export default function BookTab({ project, onSaved }: Props) {
  const slug = project.slug
  // Counts whole-book reviews, so the fix queue reloads after each one
  const [reviews, setReviews] = useState(0)
  const preflightData = useApiData(() => bookApi.getPreflight(slug), [slug])
  const preflight = preflightData.data
  const reviewAction = useAction()
  const exportAction = useAction<ExportFormat>()
  const info = useBookInfoForm(project, onSaved, () => void preflightData.reload())

  return (
    <div className="stack">
      <BookFinishedCard project={project} onSaved={onSaved} />
      {!project.translation_of && <PrefillCard project={project} onAccepted={info.acceptSuggestions} />}
      <BookInfoCard info={info} />

      <CoverCard
        project={project}
        onSaved={(saved) => {
          onSaved(saved)
          void preflightData.reload()
        }}
      />

      <BookReviewSection
        slug={slug}
        reviewAction={reviewAction}
        exportBusy={exportAction.busy}
        onReviewed={async () => {
          setReviews((n) => n + 1)
          await preflightData.reload()
        }}
      />

      <CraftBatchSection slug={slug} />

      {!project.translation_of && <FixQueue slug={slug} refreshKey={reviews} />}

      <ContentNotesCard slug={slug} />

      <AppendixCard slug={slug} />

      <ExportCard
        slug={slug}
        preflight={preflight}
        preflightError={preflightData.error}
        exportAction={exportAction}
        reviewBusy={reviewAction.busy}
      />

      <PrintCard project={project} onSaved={onSaved} ready={!!preflight?.ok} />

      <AudiobookCard slug={slug} />

      <EditorImportCard slug={slug} />

      <EnglishEditionCard project={project} />
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'book',
  labelKey: 'tabs.book',
  descKey: 'tabDesc.book',
  order: 70,
  group: 'review',
  icon: BookCheck,
  commands: [
    { id: 'export', labelKey: 'book.exportAction', descKey: 'book.exportIntro', icon: Download, target: 'book#export' },
    { id: 'cover', labelKey: 'covers.action', descKey: 'covers.actionDesc', icon: Image, target: 'book#cover' },
  ],
  render: ({ project, setProject }) => <BookTab project={project} onSaved={setProject} />,
}
