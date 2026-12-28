import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import type { BookLanguage, Genre } from '../api'
import { recipeExtras, recipeSettings } from '../genreRecipes'
import { projectsApi, type GenreRecipe } from '../projectsApi'
import type { StyleTemplate } from '../syncApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import GenreMixGrid from './GenreMixGrid'
import GenreOptions from './GenreOptions'
import GenreRecipes from './GenreRecipes'

/** Creates a book and opens it. `loadErrors`: what the page around it could not load. */
export default function NewBookForm({ templates, loadErrors }: { templates: StyleTemplate[]; loadErrors: unknown[] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre | ''>('')
  const [extraGenres, setExtraGenres] = useState<Genre[]>([])
  const [recipe, setRecipe] = useState<GenreRecipe | null>(null)
  const [templateId, setTemplateId] = useState('')
  const { run, error: createError } = useAction()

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
      <ErrorMessage error={[createError, ...loadErrors]} />
    </section>
  )
}
