import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Navigate, Route, Routes, useParams } from 'react-router-dom'
import { api, type Project } from '../api'
import BackupCard from '../components/BackupCard'
import BibleTab from '../components/BibleTab'
import BookTab from '../components/BookTab'
import ChaptersTab from '../components/ChaptersTab'
import ChapterView from '../components/ChapterView'
import CostsTab, { BudgetBanner } from '../components/CostsTab'
import { ErrorMessage } from '../components/ErrorMessage'
import MarketingTab from '../components/MarketingTab'
import OutlineTab from '../components/OutlineTab'
import ScriptTab from '../components/ScriptTab'
import { SeriesBanner, SeriesBiblePanel } from '../components/SeriesPanels'
import SettingsTab from '../components/SettingsTab'
import StyleTab from '../components/StyleTab'
import TimelineTab from '../components/TimelineTab'
import TranslationTab from '../components/TranslationTab'

function ChapterRoute({ project }: { project: Project }) {
  const { number = '1' } = useParams()
  return <ChapterView key={number} project={project} number={Number(number)} />
}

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
      {project.translation_of && (
        <p className="hint">
          {t('translation.banner')}{' '}
          <Link to={`/projects/${encodeURIComponent(project.translation_of)}`}>{project.translation_of}</Link>
        </p>
      )}
      <SeriesBanner project={project} onChanged={setProject} />
      <BudgetBanner slug={slug} />
      <nav className="tabs">
        <NavLink to={`${base}/chapters`}>{t('tabs.chapters')}</NavLink>
        {!project.translation_of && <NavLink to={`${base}/script`}>{t('tabs.script')}</NavLink>}
        {!project.translation_of && <NavLink to={`${base}/outline`}>{t('tabs.outline')}</NavLink>}
        <NavLink to={`${base}/bible`}>{t('tabs.bible')}</NavLink>
        {!project.translation_of && <NavLink to={`${base}/timeline`}>{t('tabs.timeline')}</NavLink>}
        {project.translation_of ? (
          <NavLink to={`${base}/translation`}>{t('tabs.translation')}</NavLink>
        ) : (
          <NavLink to={`${base}/style`}>{t('tabs.style')}</NavLink>
        )}
        <NavLink to={`${base}/book`}>{t('tabs.book')}</NavLink>
        <NavLink to={`${base}/marketing`}>{t('tabs.marketing')}</NavLink>
        <NavLink to={`${base}/settings`}>{t('tabs.settings')}</NavLink>
        <NavLink to={`${base}/costs`}>{t('costs.tab')}</NavLink>
      </nav>
      <Routes>
        <Route index element={<Navigate to="chapters" replace />} />
        <Route path="chapters" element={<ChaptersTab project={project} />} />
        <Route path="translation" element={<TranslationTab project={project} />} />
        <Route path="chapters/:number" element={<ChapterRoute project={project} />} />
        <Route path="script" element={<ScriptTab slug={slug} />} />
        <Route path="outline" element={<OutlineTab slug={slug} />} />
        <Route path="timeline" element={<TimelineTab slug={slug} />} />
        <Route
          path="bible"
          element={
            <>
              <BibleTab slug={slug} />
              <SeriesBiblePanel project={project} />
            </>
          }
        />
        <Route path="costs" element={<CostsTab slug={slug} />} />
        <Route path="style" element={<StyleTab slug={slug} />} />
        <Route path="book" element={<BookTab project={project} onSaved={setProject} />} />
        <Route path="marketing" element={<MarketingTab project={project} onSaved={setProject} />} />
        <Route
          path="settings"
          element={
            <>
              <SettingsTab project={project} onSaved={setProject} />
              <BackupCard project={project} />
            </>
          }
        />
      </Routes>
    </main>
  )
}
