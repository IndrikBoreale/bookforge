import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { BookLanguage, Genre, Project } from '../api'
import { recipeExtras, recipeSettings } from '../genreRecipes'
import { projectsApi, type GenreRecipe } from '../projectsApi'
import { syncApi } from '../syncApi'
import { useApiData } from '../useApi'
import { useCreateForm } from '../useCreateForm'
import { ErrorMessage } from './ErrorMessage'
import GenreMixGrid from './GenreMixGrid'
import GenreOptions from './GenreOptions'
import GenreRecipes from './GenreRecipes'

type Draft = {
  title: string
  language: BookLanguage
  genre: Genre | ''
  extraGenres: Genre[]
  /** The one applied last; it counts as long as its main genre is kept */
  recipe: GenreRecipe | null
  templateId: string
}
const EMPTY: Draft = { title: '', language: 'de', genre: '', extraGenres: [], recipe: null, templateId: '' }

/** Creates a book and opens it. `quiet`: another open form has the filled button; `onCreated`: it was
 * created, but the author stays. */
export default function NewBookForm({ quiet, onCreated, onBusy }: { quiet: boolean; onCreated: () => unknown; onBusy: (busy: boolean) => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const templates = useApiData(() => syncApi.listTemplates(), [])
  const fitting = (language: BookLanguage) => (templates.data ?? []).filter((tpl) => tpl.language === language)

  const { values, edit, busy, error, form } = useCreateForm(
    EMPTY,
    async ({ title, language, genre, extraGenres, recipe, templateId }): Promise<Project> => {
      const extras = extraGenres.filter((g) => g !== genre)
      // Its custom rules are in the language the book had when the recipe was applied
      const applied = recipe?.genre === genre && (await projectsApi.listRecipes(language)).find((r) => r.id === recipe.id)
      return projectsApi.createProject({
        title: title.trim(),
        language,
        genre: genre as Genre, // required in the form
        extra_genres: extras,
        // Subgenres, spice and rules of an applied recipe, as long as its main genre is kept
        genre_settings: applied ? recipeSettings(applied, extras) : undefined,
        template_id: fitting(language).find((tpl) => tpl.id === templateId)?.id,
      })
    },
    (project) => navigate(`/projects/${encodeURIComponent(project.slug)}`),
    { reload: onCreated, comparable: (draft) => [draft.title.trim(), draft.genre, draft.templateId] },
  )
  useEffect(() => onBusy(busy), [onBusy, busy])
  const { title, language, genre, extraGenres, templateId } = values
  const available = fitting(language)
  const chosen = available.find((tpl) => tpl.id === templateId)

  return (
    <section className="card">
      <h2>{t('home.new.book')}</h2>
      <form {...form} className="inline-form">
        <input
          aria-label={t('projects.title')}
          placeholder={t('projects.titlePlaceholder')}
          value={title}
          onChange={(e) => edit({ title: e.target.value })}
          required
        />
        <select aria-label={t('projects.bookLanguage')} value={language} onChange={(e) => edit({ language: e.target.value as BookLanguage })}>
          <option value="de">{t('bookLanguage.de')}</option>
          <option value="en">{t('bookLanguage.en')}</option>
        </select>
        <select aria-label={t('projects.genre')} value={genre} onChange={(e) => edit({ genre: e.target.value as Genre })} required>
          <option value="" disabled>
            {t('genre.choose')}
          </option>
          <GenreOptions />
        </select>
        {genre && (
          <GenreMixGrid
            genre={genre}
            selected={extraGenres}
            onToggle={(g, on) => edit({ extraGenres: on ? [...extraGenres, g] : extraGenres.filter((x) => x !== g) })}
          />
        )}
        {available.length > 0 && (
          <select aria-label={t('templates.choose')} value={chosen?.id ?? ''} onChange={(e) => edit({ templateId: e.target.value })}>
            <option value="">{t('templates.none')}</option>
            {available.map((tpl) => (
              <option key={tpl.id} value={tpl.id}>
                {tpl.name}
              </option>
            ))}
          </select>
        )}
        <button type="submit" className={quiet ? 'secondary' : undefined} disabled={busy || !title.trim() || !genre}>
          {t('projects.create')}
        </button>
      </form>
      <GenreRecipes
        language={language}
        hasChoice={!!genre}
        onApply={(recipe) => edit({ genre: recipe.genre, extraGenres: recipeExtras(recipe), recipe })}
      />
      {chosen && chosen.missing.length > 0 && <p className="muted">{t('templates.missing', { titles: chosen.missing.join(', ') })}</p>}
      <ErrorMessage error={[error, templates.error]} />
    </section>
  )
}
