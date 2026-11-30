import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type ScriptFile } from '../api'
import { ErrorMessage } from './ErrorMessage'

export default function ScriptTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const [files, setFiles] = useState<ScriptFile[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [content, setContent] = useState('')
  const [error, setError] = useState<unknown>(null)

  const reload = useCallback(
    () => api.listScript(slug).then(setFiles).catch(setError),
    [slug],
  )

  useEffect(() => {
    void reload()
  }, [reload])

  async function open(name: string) {
    setError(null)
    try {
      setContent((await api.readScript(slug, name)).content)
      setSelected(name)
    } catch (err) {
      setError(err)
    }
  }

  async function upload(list: FileList | null) {
    if (!list?.length) return
    setError(null)
    try {
      await api.uploadScript(slug, Array.from(list))
      await reload()
    } catch (err) {
      setError(err)
    }
  }

  async function remove(name: string) {
    if (!confirm(t('script.confirmDelete', { name }))) return
    try {
      await api.deleteScript(slug, name)
      if (selected === name) setSelected(null)
      await reload()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <section className="card">
      <p className="muted">{t('script.intro')}</p>
      <label className="upload">
        {t('script.upload')}
        <input
          type="file"
          accept=".md,.txt,.epub,.pdf,text/markdown,text/plain,application/epub+zip,application/pdf"
          multiple
          onChange={(e) => {
            void upload(e.target.files)
            e.target.value = ''
          }}
        />
      </label>
      <ErrorMessage error={error} />

      {files.length === 0 ? (
        <p className="muted">{t('script.empty')}</p>
      ) : (
        <div className="split">
          <ul className="file-list">
            {files.map((f) => (
              <li key={f.name} className={f.name === selected ? 'active' : ''}>
                <button className="link" onClick={() => void open(f.name)}>
                  {f.name}
                </button>
                <span className="muted">{(f.size / 1024).toFixed(1)} KB</span>
                <button className="danger small" onClick={() => void remove(f.name)}>
                  {t('common.delete')}
                </button>
              </li>
            ))}
          </ul>
          {selected && <pre className="preview">{content}</pre>}
        </div>
      )}
    </section>
  )
}
