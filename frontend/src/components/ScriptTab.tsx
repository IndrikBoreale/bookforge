import { FileText, ScrollText } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { projectsApi } from '../projectsApi'
import { scriptReviewApi, type ScriptReview } from '../scriptReviewApi'
import { ErrorMessage } from './ErrorMessage'
import ScriptReviewPanel from './ScriptReviewPanel'
import { useAction, useApiData } from '../useApi'
import type { ProjectTab } from '../projectTab'

export default function ScriptTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const [selected, setSelected] = useState<string | null>(null)
  const [content, setContent] = useState('')
  const [uploaded, setUploaded] = useState(false)
  const { data, setData, error: loadError, reload } = useApiData(
    () => Promise.all([projectsApi.listScript(slug), scriptReviewApi.getScriptReview(slug)]),
    [slug],
  )
  const files = data?.[0] ?? []
  const review = data?.[1] ?? null
  const setReview = (rev: ScriptReview) => setData((d) => (d ? [d[0], rev] : d))
  const { run, error } = useAction()
  const { run: runAnalysis, busy: analyzing, error: reviewError } = useAction()

  async function analyze() {
    const result = await runAnalysis(() => scriptReviewApi.analyzeScript(slug))
    if (result) setReview(result)
  }

  async function open(name: string) {
    await run(async () => {
      setContent((await projectsApi.readScript(slug, name)).content)
      setSelected(name)
    })
  }

  async function upload(list: FileList | null) {
    if (!list?.length) return
    await run(async () => {
      await projectsApi.uploadScript(slug, Array.from(list))
      setUploaded(true)
      await reload()
      // Show right away what was extracted and where the script contradicts itself
      await analyze()
    })
  }

  async function remove(name: string) {
    if (!confirm(t('script.confirmDelete', { name }))) return
    await run(async () => {
      await projectsApi.deleteScript(slug, name)
      if (selected === name) setSelected(null)
      await reload()
    })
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
        <ErrorMessage error={[error, loadError]} />
        {uploaded && (
          <p className="hint">
            {t('prefill.ready')} <Link to={`/projects/${encodeURIComponent(slug)}/book`}>{t('prefill.openBook')}</Link>
          </p>
        )}

        {files.length === 0 ? (
          <EmptyState icon={FileText} title={t('script.empty')} />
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

export const tab: ProjectTab = {
  path: 'script',
  labelKey: 'tabs.script',
  descKey: 'tabDesc.script',
  order: 20,
  group: 'write',
  icon: ScrollText,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <ScriptTab slug={slug} />,
}
