import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { BookLanguage } from '../api'
import { projectsApi, type GenreRecipe } from '../projectsApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'
import Intro from './ui/Intro'

/**
 * "Your genre is missing?": styles without a genre of their own as combinations of genres,
 * with a search field. Apply asks first when a genre is already chosen.
 */
export default function GenreRecipes({
  language,
  hasChoice,
  keepsRules = false,
  onApply,
}: {
  language: BookLanguage
  hasChoice: boolean
  /** The form has switched-off and custom rules, which the question before applying mentions. */
  keepsRules?: boolean
  onApply: (recipe: GenreRecipe) => void
}) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const { data, error } = useApiData(() => projectsApi.listRecipes(language), [language])
  const q = query.trim().toLowerCase()
  const shown = (data ?? []).filter((r) => !q || `${r.label} ${r.description} ${r.summary}`.toLowerCase().includes(q))

  function apply(r: GenreRecipe) {
    const question = [t('genre.recipeConfirm', { recipe: r.label }), ...(keepsRules ? [t('genre.recipeKeeps')] : [])]
    if (hasChoice && !confirm(question.join(' '))) return
    onApply(r)
  }

  return (
    <details id="genre-recipes" className="genre-recipes">
      <summary>{t('genre.recipesHeading')}</summary>
      <Intro textKey="genre.recipesIntro" />
      <input
        type="search"
        aria-label={t('genre.recipeSearch')}
        placeholder={t('genre.recipeSearch')}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <ul className="genre-recipe-list">
        {shown.map((r) => (
          <li key={r.id}>
            <span className="tip-row">
              <strong>{r.label}</strong>
              <InfoTip text={r.description} />
            </span>
            <span className="muted">
              {r.summary}
              {r.settings.spice && ` · ${t('settings.spice')}: ${t(`settings.spiceLevel.${r.settings.spice}`)}`}
              {r.settings.disabled.length > 0 && ` · ${t('genre.recipeDisabled', { count: r.settings.disabled.length })}`}
              {r.settings.custom.length > 0 && ` · ${t('genre.recipeCustom', { count: r.settings.custom.length })}`}
            </span>
            <button type="button" className="small secondary" onClick={() => apply(r)}>
              {t('genre.recipeApply')}
            </button>
          </li>
        ))}
        {data && shown.length === 0 && <li className="muted">{t('genre.recipeNone')}</li>}
      </ul>
      <ErrorMessage error={error} />
    </details>
  )
}
