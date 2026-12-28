import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { coverUrl } from '../coversApi'
import { useAnchor } from '../useAnchor'
import { useCover } from '../useCover'
import { useFormat } from '../useFormat'
import BookCover from './BookCover'
import CoverUpload from './CoverUpload'
import { ErrorMessage } from './ErrorMessage'
import Intro from './ui/Intro'

/** Uploads, replaces and removes the book's cover. */
export default function CoverCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const anchor = useAnchor('cover')
  const { cover } = project
  const { info, upload, remove, busy, uploading, error } = useCover(project, onSaved)

  return (
    <section className="card stack cover-card" {...anchor}>
      <h3>{t('covers.heading')}</h3>
      <div className="cover-row">
        <BookCover project={project} size="large" alt={t('covers.alt', { title: project.title })} />
        <div className="stack">
          <Intro textKey="covers.intro" />
          <CoverUpload busy={busy} onFile={(file) => void upload(file)}>
            {t(cover ? 'covers.replace' : 'covers.upload')}
          </CoverUpload>
          {uploading && <p className="muted">{t('covers.uploading')}</p>}
          {info && <p className="muted">{t('covers.size', { width: fmt.number(info.width), height: fmt.number(info.height) })}</p>}
          {info?.small && <p className="hint warn">{t('covers.small')}</p>}
          {cover && (
            <div className="row">
              <a href={coverUrl(project, 'full')} target="_blank" rel="noreferrer">
                {t('covers.open')}
              </a>
              <button
                type="button"
                className="small danger"
                disabled={busy}
                onClick={() => {
                  if (confirm(t('covers.confirmRemove', { title: project.title }))) void remove()
                }}
              >
                {t('covers.remove')}
              </button>
            </div>
          )}
          <ErrorMessage error={error} />
        </div>
      </div>
    </section>
  )
}
