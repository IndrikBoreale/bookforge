import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { coverChanged } from '../cover'
import { coversApi, coverUrl } from '../coversApi'
import { useAction, useApiData } from '../useApi'
import { useAnchor } from '../useAnchor'
import { useFormat } from '../useFormat'
import BookCover from './BookCover'
import { ErrorMessage } from './ErrorMessage'

/** Uploads, replaces and removes the book's cover. */
export default function CoverCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const anchor = useAnchor('cover')
  const { slug, cover } = project
  const { run, busy, busyKey, error } = useAction<'upload' | 'remove'>()
  const loaded = useApiData(async () => ({ cover, info: cover ? await coversApi.info(slug) : null }), [slug, cover])
  // Not the size of the picture before
  const info = loaded.data?.cover === cover ? loaded.data.info : null

  async function change(action: () => Promise<Project>, key: 'upload' | 'remove') {
    const saved = await run(action, key)
    if (!saved) return
    onSaved(saved)
    coverChanged()
  }

  return (
    <section className="card stack cover-card" {...anchor}>
      <h3>{t('covers.heading')}</h3>
      <div className="cover-row">
        <BookCover project={project} size="large" alt={t('covers.alt', { title: project.title })} />
        <div className="stack">
          <p className="muted">{t('covers.intro')}</p>
          <label className="upload">
            {t(cover ? 'covers.replace' : 'covers.upload')}
            <input
              type="file"
              accept="image/jpeg,image/png"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) void change(() => coversApi.upload(slug, file), 'upload')
                e.target.value = ''
              }}
            />
          </label>
          {busyKey === 'upload' && <p className="muted">{t('covers.uploading')}</p>}
          {info && <p className="muted">{t('covers.size', { width: fmt.number(info.width), height: fmt.number(info.height) })}</p>}
          {info?.small && <p className="hint">{t('covers.small')}</p>}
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
                  if (confirm(t('covers.confirmRemove', { title: project.title }))) void change(() => coversApi.remove(slug), 'remove')
                }}
              >
                {t('covers.remove')}
              </button>
            </div>
          )}
          <ErrorMessage error={[error, loaded.error]} />
        </div>
      </div>
    </section>
  )
}
