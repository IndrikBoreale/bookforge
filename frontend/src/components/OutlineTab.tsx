import { ListTree } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { outlineApi, type Outline } from '../outlineApi'
import { useApiData } from '../useApi'
import { editsProposal } from '../useCrudList'
import { ErrorMessage } from './ErrorMessage'
import LengthLimitsCard from './LengthLimitsCard'
import OutlineEditor from './OutlineEditor'
import SetupsCard from './OutlineSetupsCard'
import StoryMatrix from './StoryMatrix'
import type { ReplaceProposals } from './StoryMatrixRegenerate'
import ThreadsCard from './OutlineThreadsCard'
import { useSetupList, useThreadList } from './outlineLists'
import type { ProjectTab } from '../projectTab'

export default function OutlineTab({
  project,
  setProject,
}: {
  project: Project
  setProject: (p: Project) => void
}) {
  const { t } = useTranslation()
  const slug = project.slug
  // Saved limits change the outline's length report; the editor refreshes it and keeps its edits
  const [limitsVersion, setLimitsVersion] = useState(0)
  // The matrix shows the saved outline and is planned from it
  const [outline, setOutline] = useState<{ saved: Outline | null; dirty: boolean }>({ saved: null, dirty: false })
  const { data, error, reload } = useApiData(
    () => Promise.all([outlineApi.listThreads(slug), outlineApi.listSetups(slug)]),
    [slug],
  )
  const [threads, setups] = data ?? [[], []]
  const threadList = useThreadList(slug, reload)
  const setupList = useSetupList(slug, reload)
  // Claude's new proposals replace the old ones, also one that is being edited: ask before,
  // and take no input until the new ones are here
  const [replacing, setReplacing] = useState(0)
  // Threads found in the text of a chapter stay
  const planned = threads.filter((th) => th.events.length === 0)
  const editing = editsProposal(planned, threadList) || editsProposal(setups, setupList)
  const proposals: ReplaceProposals = {
    warning: editing ? t('leave.replacesProposal') : '',
    running: replacing > 0,
    replace: async (action) => {
      setReplacing((n) => n + 1)
      try {
        const result = await action()
        await reload()
        return result
      } finally {
        setReplacing((n) => n - 1)
      }
    },
  }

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
      <OutlineEditor key={slug} slug={slug} shared={(project.branch_from ?? 1) - 1} proposals={proposals} limitsVersion={limitsVersion} onOutline={setOutline} />
      <StoryMatrix
        slug={slug}
        lists={data}
        outline={outline.saved}
        plan={!outline.saved?.entries.length ? 'none' : outline.dirty ? 'unsaved' : 'saved'}
        proposals={proposals}
      />
      <ThreadsCard threads={data && threads} list={threadList} locked={replacing > 0} />
      <SetupsCard setups={data && setups} threads={threads} list={setupList} locked={replacing > 0} />
    </>
  )
}

export const tab: ProjectTab = {
  path: 'outline',
  labelKey: 'tabs.outline',
  descKey: 'tabDesc.outline',
  order: 20,
  area: 'plan',
  icon: ListTree,
  visible: (project) => !project.translation_of,
  render: ({ project, setProject }) => <OutlineTab project={project} setProject={setProject} />,
}
