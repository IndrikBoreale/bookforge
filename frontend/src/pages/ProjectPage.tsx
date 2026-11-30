import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Navigate, Route, Routes, useParams } from 'react-router-dom'
import { api, type Project } from '../api'
import BibleTab from '../components/BibleTab'
import { ErrorMessage } from '../components/ErrorMessage'
import ScriptTab from '../components/ScriptTab'
import SettingsTab from '../components/SettingsTab'
import StyleTab from '../components/StyleTab'

export default function ProjectPage() {
  const { slug = '' } = useParams()
  const { t } = useTranslation()
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    api.getProject(slug).then(setProject).catch(setError)
  }, [slug])

  const base = `/projects/${encodeURIComponent(slug)}`

  if (error) return <ErrorMessage error={error} />
  if (!project) return <p className="muted">…</p>

  return (
    <main>
      <h2 className="project-title">{project.title}</h2>
      <nav className="tabs">
        <NavLink to={`${base}/script`}>{t('tabs.script')}</NavLink>
        <NavLink to={`${base}/bible`}>{t('tabs.bible')}</NavLink>
        <NavLink to={`${base}/style`}>{t('tabs.style')}</NavLink>
        <NavLink to={`${base}/settings`}>{t('tabs.settings')}</NavLink>
      </nav>
      <Routes>
        <Route index element={<Navigate to="script" replace />} />
        <Route path="script" element={<ScriptTab slug={slug} />} />
        <Route path="bible" element={<BibleTab slug={slug} />} />
        <Route path="style" element={<StyleTab slug={slug} />} />
        <Route
          path="settings"
          element={<SettingsTab project={project} onSaved={setProject} />}
        />
      </Routes>
    </main>
  )
}
