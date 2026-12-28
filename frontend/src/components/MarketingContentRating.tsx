import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { MarketingOverview } from '../marketingApi'

/** Age and strong categories from the content notes, next to the KDP listing texts (local). */
export default function MarketingContentRating({ slug, rating }: { slug: string; rating: MarketingOverview['content_rating'] }) {
  const { t } = useTranslation()
  return (
    <section className="card stack marketing-rating">
      <h3>{t('marketing.rating.heading')}</h3>
      {rating ? (
        <>
          <p>
            <strong>{t('contentNotes.minAge', { age: rating.min_age })}</strong>
          </p>
          <p>
            {rating.categories.length > 0
              ? rating.categories
                  .map((c) => `${t(`contentNotes.category.${c.category}`)} (${t(`contentNotes.level.${c.level}`)})`)
                  .join(', ')
              : t('marketing.rating.mild')}
          </p>
          {rating.adult && <p className="hint warn">{t('marketing.rating.adult')}</p>}
          {rating.target_age != null && rating.min_age > rating.target_age && (
            <p className="hint warn">{t('contentNotes.aboveTarget', { target: rating.target_age })}</p>
          )}
          {rating.unrated > 0 && <p className="hint warn">{t('marketing.rating.unrated', { count: rating.unrated })}</p>}
          <p className="muted">{t('marketing.rating.help')}</p>
        </>
      ) : (
        <p className="muted">{t('marketing.rating.none')}</p>
      )}
      <Link to={`/projects/${slug}/book-info`}>{t('marketing.rating.open')}</Link>
    </section>
  )
}
