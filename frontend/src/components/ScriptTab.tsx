import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type ScriptFile, type ScriptReview } from '../api'
import { ErrorMessage } from './ErrorMessage'
import ScriptReviewPanel from './ScriptReviewPanel'

export default function ScriptTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const [files, setFiles] = useState<ScriptFile[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [content, setContent] = useState('')
  const [review, setReview] = useState<ScriptReview | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [reviewError, setReviewError] = useState<unknown>(null)

  const reload = useCallback(
    () =>
      Promise.all([api.listScript(slug), api.getScriptReview(slug)])
        .then(([list, rev]) => {
          setFiles(list)
          setReview(rev)
        })
        .catch(setError),
    [slug],
  )

  useEffect(() => {
    void reload()
  }, [reload])

  async function analyze() {
    setReviewError(null)
    setAnalyzing(true)
    try {
      setReview(await api.analyzeScript(slug))
    } catch (err) {
      setReviewError(err)
    } finally {
      setAnalyzing(false)
    }
  }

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
      return
    }
    // Show right away what was extracted and where the script contradicts itself
    await analyze()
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
    <>
      <section className="card">
        <p className="muted">{t('script.intro')}</p>
        <label className="upload">
          {t('script.upload')}
          <input
            type="file"
            accept=".md,.txt,.epub,.pdf,text/markdown,text/plain,application/epub+zip,application/pdf"
            multiple
            disabled={analyzing}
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
      <ErrorMessage error={reviewError} />
      <ScriptReviewPanel
        slug={slug}
        review={review}
        analyzing={analyzing}
        onAnalyze={() => void analyze()}
        onChange={setReview}
      />
    </>
  )
}
