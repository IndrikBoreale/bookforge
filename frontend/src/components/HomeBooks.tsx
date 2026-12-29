import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { projectLabel } from '../projectLabel'
import BookCover from './BookCover'

/** All books but the last one as covers, with title and state below. */
export default function HomeBooks({ projects, stateOf }: { projects: Project[]; stateOf: (p: Project) => string }) {
  const { t } = useTranslation()
  if (projects.length === 0) return null
  return (
    <section aria-labelledby="home-books">
      <h2 id="home-books">{t('home.others')}</h2>
      <ul className="book-shelf">
        {projects.map((p) => (
          <li key={p.slug}>
            <Link to={`/projects/${encodeURIComponent(p.slug)}`}>
              <BookCover project={p} />
              <strong>{projectLabel(p)}</strong>
              <span className="muted">{stateOf(p)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
