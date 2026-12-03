import { Library } from 'lucide-react'
import EmptyState from '../components/ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { GENRES, type BookLanguage, type Genre } from '../api'
import { libraryApi, type LibraryItem, type LibraryItemDetail, type LibraryKind } from '../libraryApi'
import { ErrorMessage } from '../components/ErrorMessage'
import { useAction, useApiData, usePolling } from '../useApi'
import MetricsView from '../components/MetricsView'
import { useFormat } from '../useFormat'
import type { Page } from '../page'

export const page: Page = { path: '/library', labelKey: 'nav.library', icon: Library, navOrder: 20 }

export default function LibraryPage() {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data: library, error: loadError, reload } = useApiData(() => libraryApi.listLibrary(), [])
  const items = library ?? []
  const [kind, setKind] = useState<LibraryKind>('reference')
  const [open, setOpen] = useState<LibraryItemDetail | null>(null)
  const { run, busyKey, error: actionError } = useAction<'upload'>()
  const busy = busyKey === 'upload'
  const error = [actionError, loadError]

  // Reload regularly while books are being indexed.
  usePolling(!!library?.some((i) => i.index_status === 'pending'), reload, 3000)

  async function upload(list: FileList | null) {
    if (!list?.length) return
    await run(async () => {
      await libraryApi.uploadLibrary(Array.from(list), kind)
      await reload()
    }, 'upload')
  }

  async function update(
    item: LibraryItem,
    data: Partial<Omit<LibraryItem, 'genre'>> & { genre?: Genre | 'both' },
  ) {
    await run(async () => {
      await libraryApi.updateLibraryItem(item.id, data)
      await reload()
      if (open?.id === item.id) setOpen(await libraryApi.getLibraryItem(item.id))
    })
  }

  async function toggle(item: LibraryItem) {
    if (open?.id === item.id) return setOpen(null)
    const detail = await run(() => libraryApi.getLibraryItem(item.id))
    if (detail) setOpen(detail)
  }

  async function remove(item: LibraryItem) {
    if (!confirm(t('library.confirmDelete', { title: item.title }))) return
    await run(async () => {
      await libraryApi.deleteLibraryItem(item.id)
      if (open?.id === item.id) setOpen(null)
      await reload()
    })
  }


  return (
    <main>
      <h2 className="project-title">{t('library.heading')}</h2>
      <section className="card">
        <p className="muted">{t('library.intro')}</p>
        <div className="row">
          <label>
            {t('library.kind')}
            <select value={kind} onChange={(e) => setKind(e.target.value as LibraryKind)}>
              <option value="reference">{t('libraryKind.reference')}</option>
              <option value="own">{t('libraryKind.own')}</option>
            </select>
          </label>
          <label className="upload">
            {busy ? t('library.uploading') : t('library.upload')}
            <input
              type="file"
              accept=".pdf,.epub,.txt,.md"
              multiple
              disabled={busy}
              onChange={(e) => {
                void upload(e.target.files)
                e.target.value = ''
              }}
            />
          </label>
        </div>
        <ErrorMessage error={error} />

        {items.length === 0 ? (
          <EmptyState icon={Library} title={t('library.empty')} />
        ) : (
          <ul className="library-list">
            {items.map((item) => (
              <li key={item.id}>
                <div className="library-head">
                  <button className="link" onClick={() => void toggle(item)}>
                    <strong>{item.title}</strong>
                  </button>
                  {item.author && <span className="muted">{item.author}</span>}
                  <span className="muted">
                    {t('library.words', { count: item.word_count, n: fmt.number(item.word_count) })}
                  </span>
                  {item.source_project && <span className="badge">{t('library.fromChapters')}</span>}
                  <span className={`badge status-${item.index_status}`}>
                    {t(`indexStatus.${item.index_status}`)}
                  </span>
                </div>
                <div className="row">
                  <label>
                    {t('library.kind')}
                    <select
                      value={item.kind}
                      onChange={(e) => void update(item, { kind: e.target.value as LibraryKind })}
                    >
                      <option value="reference">{t('libraryKind.reference')}</option>
                      <option value="own">{t('libraryKind.own')}</option>
                    </select>
                  </label>
                  <label>
                    {t('library.language')}
                    <select
                      value={item.language}
                      onChange={(e) =>
                        void update(item, { language: e.target.value as BookLanguage })
                      }
                    >
                      <option value="de">{t('bookLanguage.de')}</option>
                      <option value="en">{t('bookLanguage.en')}</option>
                    </select>
                  </label>
                  <label>
                    {t('library.genre')}
                    <select
                      value={item.genre ?? 'both'}
                      onChange={(e) => void update(item, { genre: e.target.value as Genre | 'both' })}
                    >
                      <option value="both">{t('genre.both')}</option>
                      {GENRES.map((g) => (
                        <option key={g} value={g}>
                          {t(`genre.${g}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    {t('library.weight')}
                    <input
                      type="number"
                      min={0}
                      max={10}
                      step={0.5}
                      defaultValue={item.weight}
                      key={item.weight}
                      onBlur={(e) => {
                        const weight = Number(e.target.value)
                        if (weight !== item.weight) void update(item, { weight })
                      }}
                    />
                  </label>
                  {(item.index_status === 'failed' || item.index_status === 'unavailable') && (
                    <button
                      className="small secondary"
                      onClick={() => void libraryApi.reindexLibraryItem(item.id).then(reload)}
                    >
                      {t('library.reindex')}
                    </button>
                  )}
                  <button className="small danger" onClick={() => void remove(item)}>
                    {t('common.delete')}
                  </button>
                </div>
                {open?.id === item.id && (
                  <div className="library-detail">
                    {open.metrics && <MetricsView metrics={open.metrics} />}
                    <p className="muted">{t('library.excerpt')}</p>
                    <blockquote>{open.excerpt} …</blockquote>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  )
}
