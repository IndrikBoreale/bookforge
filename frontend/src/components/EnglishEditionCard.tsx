import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import type { Project } from '../api'
import { translationApi } from '../translationApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import Intro from './ui/Intro'

/** Creates or opens the English edition of a German book; nothing for translations and plot variants. */
export default function EnglishEditionCard({ project }: { project: Project }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const slug = project.slug
  const hasTranslation = !project.translation_of && !project.variant_of && project.language === 'de'
  const translationData = useApiData(
    () => (hasTranslation ? translationApi.getTranslationOf(slug) : Promise.resolve(null)),
    [slug, hasTranslation],
  )
  const translation = translationData.data
  const createAction = useAction()
  const translationError = [createAction.error, translationData.error]
  if (!hasTranslation) return null

  return (
    <section className="card stack">
      <h3>{t('translation.englishEdition')}</h3>
      {translation ? (
        <p>
          <Link to={`/projects/${encodeURIComponent(translation.slug)}/translation`}>
            {t('translation.open')}
          </Link>
        </p>
      ) : (
        <>
          <Intro textKey="translation.createIntro" />
          <div className="row">
            <button
              className="secondary"
              onClick={async () => {
                const created = await createAction.run(() => translationApi.createTranslation(slug))
                if (created) navigate(`/projects/${encodeURIComponent(created.slug)}/translation`)
              }}
            >
              {t('translation.create')}
            </button>
          </div>
        </>
      )}
      <ErrorMessage error={translationError} />
    </section>
  )
}
