import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  GENRES,
  type BookLanguage,
  type Genre,
  type LibraryItem,
  type LibraryItemDetail,
  type LibraryKind,
} from '../api'
import { ErrorMessage } from '../components/ErrorMessage'
import MetricsView from '../components/MetricsView'

export default function LibraryPage() {
  const { t, i18n } = useTranslation()
  const [items, setItems] = useState<LibraryItem[]>([])
  const [kind, setKind] = useState<LibraryKind>('reference')
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState<LibraryItemDetail | null>(null)
  const [error, setError] = useState<unknown>(null)

  const reload = useCallback(() => api.listLibrary().then(setItems).catch(setError), [])

  useEffect(() => {
    void reload()
  }, [reload])

  // Solange Bücher indexiert werden, regelmäßig nachladen.
  useEffect(() => {
    if (!items.some((i) => i.index_status === 'pending')) return
    const timer = setInterval(() => void reload(), 3000)
    return () => clearInterval(timer)
  }, [items, reload])

  async function upload(list: FileList | null) {
    if (!list?.length) return
    setError(null)
    setBusy(true)
    try {
      await api.uploadLibrary(Array.from(list), kind)
      await reload()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  async function update(
    item: LibraryItem,
    data: Partial<Omit<LibraryItem, 'genre'>> & { genre?: Genre | 'both' },
  ) {
    setError(null)
    try {
      await api.updateLibraryItem(item.id, data)
      await reload()
      if (open?.id === item.id) setOpen(await api.getLibraryItem(item.id))
    } catch (err) {
      setError(err)
    }
  }

  async function toggle(item: LibraryItem) {
    if (open?.id === item.id) return setOpen(null)
    try {
      setOpen(await api.getLibraryItem(item.id))
    } catch (err) {
      setError(err)
    }
  }

  async function remove(item: LibraryItem) {
    if (!confirm(t('library.confirmDelete', { title: item.title }))) return
    try {
      await api.deleteLibraryItem(item.id)
      if (open?.id === item.id) setOpen(null)
      await reload()
    } catch (err) {
      setError(err)
    }
  }

  const num = new Intl.NumberFormat(i18n.language)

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
          <p className="muted">{t('library.empty')}</p>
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
                    {t('library.words', { count: item.word_count, n: num.format(item.word_count) })}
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
                      onClick={() => void api.reindexLibraryItem(item.id).then(reload)}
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
