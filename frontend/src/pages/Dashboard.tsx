import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { STYLE_FAMILIES, type BookLanguage, type Genre } from '../api'
import GenreMixGrid from '../components/GenreMixGrid'
import GenreOptions from '../components/GenreOptions'
import GenreRecipes from '../components/GenreRecipes'
import { recipeExtras, recipeSettings } from '../genreRecipes'
import type { GenreRecipe } from '../projectsApi'
import { projectsApi } from '../projectsApi'
import { syncApi } from '../syncApi'
import { systemApi } from '../systemApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { useAction, useApiData } from '../useApi'
import ActivityFeed from '../components/ActivityFeed'
import DashboardOverview from '../components/DashboardOverview'
import ImportCard from '../components/ImportCard'
import SeriesCard from '../components/SeriesCard'
import SyncCard from '../components/SyncCard'
import type { Page } from '../page'
import { FolderOpen } from 'lucide-react'

export const page: Page = { path: '/', labelKey: 'nav.projects', descKey: 'navDesc.projects', icon: FolderOpen, navOrder: 10 }

export default function Dashboard() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const healthData = useApiData(() => systemApi.health(), [])
  const health = healthData.data
  const offline = !!healthData.error
  const projectsData = useApiData(() => projectsApi.listProjects(), [])
  const projects = projectsData.data ?? []
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre | ''>('')
  const [extraGenres, setExtraGenres] = useState<Genre[]>([])
  const [recipe, setRecipe] = useState<GenreRecipe | null>(null)
  const templatesData = useApiData(() => syncApi.listTemplates(), [])
  const templates = templatesData.data ?? []
  const [templateId, setTemplateId] = useState('')
  const { run, error: createError } = useAction()
  const error = [createError, projectsData.error, templatesData.error]

  const available = templates.filter((tpl) => tpl.language === language)
  const chosen = available.find((tpl) => tpl.id === templateId)

  async function create(e: FormEvent) {
    e.preventDefault()
    if (!genre) return
    const extras = extraGenres.filter((g) => g !== genre)
    const project = await run(async () => {
      // Its custom rules are in the language the book had when the recipe was applied
      const applied = recipe?.genre === genre && (await projectsApi.listRecipes(language)).find((r) => r.id === recipe.id)
      return projectsApi.createProject({
        title: title.trim(),
        language,
        genre,
        extra_genres: extras,
        // Subgenres, spice and rules of an applied recipe, as long as its main genre is kept
        genre_settings: applied ? recipeSettings(applied, extras) : undefined,
        template_id: chosen?.id,
      })
    })
    if (project) navigate(`/projects/${project.slug}`)
  }

  return (
    <main>
      <DashboardOverview projects={projectsData.data} loading={projectsData.loading} />

      {projects.length > 0 && <ActivityFeed />}

      <section className="card">
        <h2>{t('ui.newProject')}</h2>
        <form className="inline-form" onSubmit={create}>
          <input
            aria-label={t('projects.title')}
            placeholder={t('projects.titlePlaceholder')}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <select
            aria-label={t('projects.bookLanguage')}
            value={language}
            onChange={(e) => setLanguage(e.target.value as BookLanguage)}
          >
            <option value="de">{t('bookLanguage.de')}</option>
            <option value="en">{t('bookLanguage.en')}</option>
          </select>
          <select
            aria-label={t('projects.genre')}
            value={genre}
            onChange={(e) => setGenre(e.target.value as Genre)}
            required
          >
            <option value="" disabled>
              {t('genre.choose')}
            </option>
            <GenreOptions />
          </select>
          {genre && (
            <GenreMixGrid
              genre={genre}
              selected={extraGenres}
              onToggle={(g, on) => setExtraGenres((xs) => (on ? [...xs, g] : xs.filter((x) => x !== g)))}
            />
          )}
          {available.length > 0 && (
            <select
              aria-label={t('templates.choose')}
              value={chosen?.id ?? ''}
              onChange={(e) => setTemplateId(e.target.value)}
            >
              <option value="">{t('templates.none')}</option>
              {available.map((tpl) => (
                <option key={tpl.id} value={tpl.id}>
                  {tpl.name}
                </option>
              ))}
            </select>
          )}
          <button type="submit" disabled={!title.trim() || !genre}>
            {t('projects.create')}
          </button>
        </form>
        <GenreRecipes
          language={language}
          hasChoice={!!genre}
          onApply={(r) => {
            setGenre(r.genre)
            setExtraGenres(recipeExtras(r))
            setRecipe(r)
          }}
        />
        {chosen && chosen.missing.length > 0 && (
          <p className="muted">{t('templates.missing', { titles: chosen.missing.join(', ') })}</p>
        )}
        <ErrorMessage error={error} />
      </section>

      <SeriesCard projects={projects} />

      <ImportCard onImported={() => void projectsData.reload()} />

      <SyncCard onSynced={() => void templatesData.reload()} />

      <section className="card">
        <h2>{t('status.heading')}</h2>
        <dl>
          <dt>{t('status.backend')}</dt>
          <dd className={offline ? 'bad' : 'good'}>
            {offline
              ? t('status.offline')
              : health
                ? `${t('status.online')} (v${health.version})`
                : '…'}
          </dd>
          {health && (
            <>
              <dt>{t('status.apiKey')}</dt>
              <dd className={health.api_key_configured ? 'good' : 'bad'}>
                {health.api_key_configured ? t('status.configured') : t('status.missing')}
              </dd>
              <dt>{t('status.languagetool')}</dt>
              <dd className={health.languagetool === 'ok' ? 'good' : 'bad'}>
                {health.languagetool === 'ok' ? t('status.ltOk') : t('status.ltMissing')}
              </dd>
              <dt>{t('status.styleModel')}</dt>
              <dd className={health.style_model === 'ok' ? 'good' : 'muted'}>
                {/* Only running models; there is one per family of related genres */}
                {STYLE_FAMILIES.filter((f) => health.style_models?.[f] === 'ok')
                  .map((f) => t('status.styleModelPerGenre', { genre: t(`styleFamily.${f}`), state: t('status.ltOk') }))
                  .join(' · ') || t('status.styleModelOff')}
              </dd>
              <dt>{t('status.dataDir')}</dt>
              <dd>
                <code>{health.data_dir}</code>
              </dd>
            </>
          )}
        </dl>
      </section>
    </main>
  )
}
