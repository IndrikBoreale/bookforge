import { projectsApi } from '../projectsApi'
import { syncApi } from '../syncApi'
import { useApiData } from '../useApi'
import ActivityFeed from '../components/ActivityFeed'
import DashboardOverview from '../components/DashboardOverview'
import ImportCard from '../components/ImportCard'
import NewBookForm from '../components/NewBookForm'
import SeriesCard from '../components/SeriesCard'
import SyncCard from '../components/SyncCard'
import SystemStatusCard from '../components/SystemStatusCard'
import type { Page } from '../page'
import { FolderOpen } from 'lucide-react'

export const page: Page = { path: '/', labelKey: 'nav.projects', descKey: 'navDesc.projects', icon: FolderOpen, navOrder: 10 }

export default function Dashboard() {
  const projectsData = useApiData(() => projectsApi.listProjects(), [])
  const projects = projectsData.data ?? []
  const templatesData = useApiData(() => syncApi.listTemplates(), [])

  return (
    <main>
      <DashboardOverview projects={projectsData.data} loading={projectsData.loading} />

      {projects.length > 0 && <ActivityFeed />}

      <NewBookForm templates={templatesData.data ?? []} loadErrors={[projectsData.error, templatesData.error]} />

      <SeriesCard projects={projects} />

      <ImportCard onImported={() => void projectsData.reload()} />

      <SyncCard onSynced={() => void templatesData.reload()} />

      <SystemStatusCard />
    </main>
  )
}
