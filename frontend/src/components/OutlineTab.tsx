import { ListTree } from 'lucide-react'
import { outlineApi } from '../outlineApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import DeriveCard from './OutlineDeriveCard'
import OutlineEditor from './OutlineEditor'
import SetupsCard from './OutlineSetupsCard'
import ThreadsCard from './OutlineThreadsCard'
import type { ProjectTab } from '../projectTab'

export default function OutlineTab({ slug }: { slug: string }) {
  const { data, error, reload } = useApiData(
    () => Promise.all([outlineApi.listThreads(slug), outlineApi.listSetups(slug)]),
    [slug],
  )
  const [threads, setups] = data ?? [[], []]

  return (
    <>
      <ErrorMessage error={error} />
      <OutlineEditor slug={slug} onGenerated={reload} />
      <DeriveCard slug={slug} reload={reload} />
      <ThreadsCard slug={slug} threads={threads} reload={reload} />
      <SetupsCard slug={slug} setups={setups} threads={threads} reload={reload} />
    </>
  )
}

export const tab: ProjectTab = {
  path: 'outline',
  labelKey: 'tabs.outline',
  order: 30,
  group: 'write',
  icon: ListTree,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <OutlineTab slug={slug} />,
}
