import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { projectsApi } from '../projectsApi'
import { syncApi } from '../syncApi'
import { useApiData } from '../useApi'
import ActivityFeed from '../components/ActivityFeed'
import DashboardOverview from '../components/DashboardOverview'
import ImportCard from '../components/ImportCard'
import NewBookForm from '../components/NewBookForm'
import SeriesCard from '../components/SeriesCard'
import { keyMissing, useSystemStatus } from '../systemStatus'
import type { Page } from '../page'
import { FolderOpen } from 'lucide-react'

export const page: Page = { path: '/', labelKey: 'nav.projects', descKey: 'navDesc.projects', icon: FolderOpen, navOrder: 10 }

export default function Dashboard() {
  const { t } = useTranslation()
  const status = useSystemStatus()
  const unreadable = status.health?.unreadable_projects ?? []
  const projectsData = useApiData(() => projectsApi.listProjects(), [])
  const projects = projectsData.data ?? []
  const templatesData = useApiData(() => syncApi.listTemplates(), [])

  return (
    <main>
      {keyMissing(status) && (
        <p className="hint warn" role="status">
          {t('home.keyMissing')} <Link to="/settings">{t('home.toSettings')}</Link>
        </p>
      )}
      {unreadable.length > 0 && <p className="hint warn">{t('home.unreadable', { folders: unreadable.join(', '), count: unreadable.length })}</p>}
      <DashboardOverview projects={projectsData.data} loading={projectsData.loading} />

      {projects.length > 0 && <ActivityFeed />}

      <NewBookForm templates={templatesData.data ?? []} loadErrors={[projectsData.error, templatesData.error]} />

      <SeriesCard projects={projects} />

      <ImportCard onImported={() => void projectsData.reload()} />
    </main>
  )
}
