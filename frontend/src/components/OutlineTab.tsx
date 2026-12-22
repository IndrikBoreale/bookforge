import { ListTree } from 'lucide-react'
import { useState } from 'react'
import type { Project } from '../api'
import { outlineApi } from '../outlineApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import LengthLimitsCard from './LengthLimitsCard'
import DeriveCard from './OutlineDeriveCard'
import OutlineEditor from './OutlineEditor'
import SetupsCard from './OutlineSetupsCard'
import StoryMatrix from './StoryMatrix'
import ThreadsCard from './OutlineThreadsCard'
import type { ProjectTab } from '../projectTab'

export default function OutlineTab({
  project,
  setProject,
}: {
  project: Project
  setProject: (p: Project) => void
}) {
  const slug = project.slug
  // Saved limits change the outline's length report; the editor refreshes it and keeps its edits
  const [limitsVersion, setLimitsVersion] = useState(0)
  const { data, error, reload } = useApiData(
    () => Promise.all([outlineApi.listThreads(slug), outlineApi.listSetups(slug)]),
    [slug],
  )
  const [threads, setups] = data ?? [[], []]

  return (
    <>
      <ErrorMessage error={error} />
      <LengthLimitsCard
        project={project}
        onSaved={(p) => {
          setProject(p)
          setLimitsVersion((v) => v + 1)
        }}
      />
      <OutlineEditor key={slug} slug={slug} shared={(project.branch_from ?? 1) - 1} onGenerated={reload} limitsVersion={limitsVersion} />
      <StoryMatrix slug={slug} reloadKey={data} />
      <DeriveCard slug={slug} reload={reload} />
      <ThreadsCard slug={slug} threads={threads} reload={reload} />
      <SetupsCard slug={slug} setups={setups} threads={threads} reload={reload} />
    </>
  )
}

export const tab: ProjectTab = {
  path: 'outline',
  labelKey: 'tabs.outline',
  descKey: 'tabDesc.outline',
  order: 30,
  group: 'write',
  icon: ListTree,
  visible: (project) => !project.translation_of,
  render: ({ project, setProject }) => <OutlineTab project={project} setProject={setProject} />,
}
