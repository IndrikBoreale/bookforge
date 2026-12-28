import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { editorImportApi, type ChapterImport, type EditorImport } from '../editorImportApi'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import '../styles/editorImport.css'

/** The changes of one chapter, each with a tick; accepted ones become a new version. */
function ChapterChanges({
  slug,
  item,
  onDone,
}: {
  slug: string
  item: ChapterImport
  onDone: (result: EditorImport) => void
}) {
  const { t } = useTranslation()
  const action = useAction()
  const [rejected, setRejected] = useState<Set<number>>(new Set())
  const accepted = item.changes.filter((c) => !rejected.has(c.id)).map((c) => c.id)

  function toggle(id: number) {
    setRejected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  async function apply(ids: number[]) {
    if (ids.length > 0 && !confirm(t('editorImport.confirmApply', { count: ids.length, n: item.chapter }))) return
    const result = await action.run(() => editorImportApi.apply(slug, item.chapter, ids))
    if (result) onDone(result)
  }

  return (
    <div className="stack">
      {item.changes.map((change) => (
        <label key={change.id} className={`editor-change ${rejected.has(change.id) ? 'rejected' : ''}`}>
          <input
            type="checkbox"
            checked={!rejected.has(change.id)}
            aria-label={t('editorImport.acceptChange', { id: change.id })}
            onChange={() => toggle(change.id)}
          />
          <span className="old">{change.old.join('\n\n') || t('editorImport.nothing')}</span>
          <span className="new">{change.new.join('\n\n') || t('editorImport.removed')}</span>
        </label>
      ))}
      <div className="row">
        <button disabled={action.busy || accepted.length === 0} onClick={() => void apply(accepted)}>
          {t('editorImport.apply', { count: accepted.length })}
        </button>
        <button className="secondary" disabled={action.busy} onClick={() => void apply([])}>
          {t('editorImport.rejectAll')}
        </button>
      </div>
      <ErrorMessage error={action.error} />
    </div>
  )
}

/** Editor round trip: import the Word file an editor returned with tracked changes. */
export default function EditorImportCard({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const data = useApiData(() => editorImportApi.get(slug), [slug])
  const upload = useAction()
  const result = data.data
  const [open, setOpen] = useState<number | null>(null)

  async function importFile(file: File | undefined) {
    if (!file) return
    const imported = await upload.run(() => editorImportApi.importFile(slug, file))
    if (imported) data.setData(imported)
  }

  return (
    <Collapsible id="editor-import" title={t('editorImport.title')} tip={t('editorImport.tip')}>
      <div className="stack editor-import">
        <p className="muted">{t('editorImport.intro')}</p>
        <label>
          {t('editorImport.file')}
          <input
            type="file"
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            disabled={upload.busy}
            onChange={(e) => {
              void importFile(e.target.files?.[0])
              e.target.value = ''
            }}
          />
        </label>
        <ErrorMessage error={[upload.error, data.error]} />
        {result && (
          <>
            <p>
              {t('editorImport.imported', {
                file: result.filename,
                date: fmt.date(result.imported_at, 'medium'),
                comments: result.comments,
              })}
            </p>
            {!result.tracked && <p className="hint warn">{t('editorImport.noTracked')}</p>}
            {result.chapters.length === 0 && <p className="muted">{t('editorImport.noChanges')}</p>}
            <ul className="stack editor-chapters">
              {result.chapters.map((item) => (
                <li key={item.chapter} className="stack">
                  <div className="row spread">
                    <strong>
                      <Link to={`/projects/${encodeURIComponent(slug)}/chapters/${item.chapter}`}>
                        {t('editorImport.chapter', { n: item.chapter })}
                        {item.title && `: ${item.title}`}
                      </Link>
                    </strong>
                    <span className="row">
                      <span className="badge">{t(`editorImport.status.${item.status}`)}</span>
                      {item.status === 'pending' && (
                        <button
                          className="small secondary"
                          onClick={() => setOpen(open === item.chapter ? null : item.chapter)}
                        >
                          {t('editorImport.review', { count: item.changes.length })}
                        </button>
                      )}
                    </span>
                  </div>
                  {item.comments > 0 && (
                    <p className="small-text muted">{t('editorImport.comments', { count: item.comments })}</p>
                  )}
                  {item.status === 'stale' && <p className="hint warn">{t('editorImport.staleHint')}</p>}
                  {open === item.chapter && item.status === 'pending' && (
                    <ChapterChanges
                      slug={slug}
                      item={item}
                      onDone={(updated) => {
                        setOpen(null)
                        data.setData(updated)
                      }}
                    />
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Collapsible>
  )
}
