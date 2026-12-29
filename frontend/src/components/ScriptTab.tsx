import { FileText, ScrollText } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { projectsApi } from '../projectsApi'
import { scriptReviewApi, type ScriptReview } from '../scriptReviewApi'
import { ErrorMessage } from './ErrorMessage'
import QueueStatus from './QueueStatus'
import ScriptReviewPanel, { ANSWERS } from './ScriptReviewPanel'
import { useAction, useApiData } from '../useApi'
import { ask, useLoss } from '../useLoss'
import { useQueuedJob } from '../useQueuedJob'
import type { ProjectTab } from '../projectTab'
import Intro from './ui/Intro'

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
  const { run, busy: changing, error } = useAction()
  const { run: runPreview, error: previewError } = useAction()

  // A new analysis has new contradictions, and changed files make the current ones out of date
  const loss = useLoss()
  const lostAnswers = () => loss('replacesAnswer', ANSWERS)
  const unsaved = () => lostAnswers() !== ''
  const analysis = useQueuedJob({ slug, kind: 'script_analysis', onFinished: reload, unsaved })
  // It reads the script as well if there is no current analysis: a second one would only cost more.
  // A current one stays, so its contradictions keep what is typed into them
  const bible = useQueuedJob({ slug, kind: 'bible_from_script', onFinished: reload })
  const readsToo = bible.busy && (review?.status === 'not_analyzed' || review?.status === 'stale')

  const analyze = () => analysis.start(() => scriptReviewApi.analyzeScript(slug))

  async function open(name: string) {
    await runPreview(async () => {
      setContent((await projectsApi.readScript(slug, name)).content)
      setSelected(name)
    })
  }

  async function upload(list: FileList | null) {
    if (!list?.length || !ask(lostAnswers())) return
    await run(async () => {
      await projectsApi.uploadScript(slug, Array.from(list))
      setUploaded(true)
      await reload()
      // Show right away what was extracted and where the script contradicts itself
      // unless that is still to come: it reads the files as they are then
      if (!analysis.waiting && !bible.waiting) await analyze()
    })
  }

  async function remove(name: string) {
    if (!ask(t('script.confirmDelete', { name }), lostAnswers())) return
    await run(async () => {
      await projectsApi.deleteScript(slug, name)
      if (selected === name) setSelected(null)
      await reload()
    })
  }

  return (
    <>
      <section className="card">
        <Intro textKey="script.intro" />
        <label className="upload">
          {t('script.upload')}
          <input
            type="file"
            accept=".md,.txt,.epub,.pdf,text/markdown,text/plain,application/epub+zip,application/pdf"
            multiple
            disabled={analysis.busy && !analysis.waiting}
            onChange={(e) => {
              void upload(e.target.files)
              e.target.value = ''
            }}
          />
        </label>
        <ErrorMessage error={[error, previewError, loadError]} />
        {uploaded && (
          <p className="hint">
            {t('prefill.ready')} <Link to={`/projects/${encodeURIComponent(slug)}/book-info`}>{t('prefill.openBook')}</Link>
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
      <QueueStatus task={analysis} locks={!!review?.analysis} />
      {readsToo && <p className="hint">{t('scriptReview.readByBible')}</p>}
      <ScriptReviewPanel
        slug={slug}
        review={review}
        analysis={{ busy: analysis.busy || readsToo, waiting: analysis.waiting || (readsToo && bible.waiting) }}
        locked={(analysis.busy && !analysis.offered) || changing}
        onAnalyze={() => ask(lostAnswers()) && void analyze()}
        onChange={setReview}
      />
    </>
  )
}

export const tab: ProjectTab = {
  path: 'script',
  labelKey: 'tabs.script',
  descKey: 'tabDesc.script',
  order: 10,
  area: 'plan',
  icon: ScrollText,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <ScriptTab slug={slug} />,
}
