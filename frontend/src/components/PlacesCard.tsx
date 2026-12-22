import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Place } from '../relationsApi'
import Collapsible from './ui/Collapsible'

/** Every confirmed place of the Story Bible with the chapters that name it. */
export default function PlacesCard({ slug, places }: { slug: string; places: Place[] }) {
  const { t } = useTranslation()
  return (
    <Collapsible id="places" title={t('relations.places.title')} tip={t('relations.places.tip')}>
      {places.length === 0 ? (
        <p className="muted">{t('relations.places.empty')}</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t('relations.places.place')}</th>
                <th>{t('relations.places.chapters')}</th>
              </tr>
            </thead>
            <tbody>
              {places.map((place) => {
                const chapters = Object.entries(place.mentions)
                return (
                  <tr key={place.id}>
                    <td>
                      <strong>{place.name}</strong>
                      {place.description && <div className="muted small-text">{place.description}</div>}
                    </td>
                    <td>
                      {chapters.length === 0 && <span className="muted">{t('relations.places.unnamed')}</span>}
                      <span className="row">
                        {chapters.map(([n, count]) => (
                          <Link
                            key={n}
                            to={`/projects/${encodeURIComponent(slug)}/chapters/${n}`}
                            title={t('relations.places.mentions', { count, n })}
                          >
                            {n}
                          </Link>
                        ))}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Collapsible>
  )
}
