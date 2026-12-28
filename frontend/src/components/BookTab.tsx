import { BookCheck, Download, Image } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { saveBlob, type Project } from '../api'
import { bookApi, type ExportFormat } from '../bookApi'
import { projectsApi, type BookInfo } from '../projectsApi'
import { translationApi } from '../translationApi'
import { useAction, useApiData } from '../useApi'
import { changes, useEdits } from '../useEdits'
import AppendixCard from './AppendixCard'
import AudiobookCard from './AudiobookCard'
import BookFinishedCard from './BookFinishedCard'
import ContentNotesCard from './ContentNotesCard'
import BookReviewSection from './BookReviewSection'
import CoverCard from './CoverCard'
import CraftBatchSection from './CraftBatchSection'
import EditorImportCard from './EditorImportCard'
import { ErrorMessage } from './ErrorMessage'
import FixQueue from './FixQueue'
import PrefillCard from './PrefillCard'
import PrintCard from './PrintCard'
import type { ProjectTab } from '../projectTab'
import { useFormat } from '../useFormat'
import { useAnchor } from '../useAnchor'
import { useUnsavedInput } from '../useUnsavedInput'

type Props = { project: Project; onSaved: (p: Project) => void }

export default function BookTab({ project, onSaved }: Props) {
  const { t } = useTranslation()
  const exportAnchor = useAnchor('export')
  const fmt = useFormat()
  const navigate = useNavigate()
  const slug = project.slug
  const hasTranslation = !project.translation_of && !project.variant_of && project.language === 'de'
  const translationData = useApiData(
    () => (hasTranslation ? translationApi.getTranslationOf(slug) : Promise.resolve(null)),
    [slug, hasTranslation],
  )
  const translation = translationData.data
  const createAction = useAction()
  const { values: info, dirty, edit, discard, stored } = useEdits<BookInfo>(project.book)
  const infoForm = useRef<HTMLFormElement>(null)
  const [currentYear] = useState(() => new Date().getFullYear())
  const [saved, setSaved] = useState(false)
  // Counts whole-book reviews, so the fix queue reloads after each one
  const [reviews, setReviews] = useState(0)
  const preflightData = useApiData(() => bookApi.getPreflight(slug), [slug])
  const preflight = preflightData.data
  const saveAction = useAction()
  const reviewAction = useAction()
  const exportAction = useAction<ExportFormat>()
  const busy = reviewAction.busy || exportAction.busy
  const error = saveAction.error
  const exportError = [exportAction.error, preflightData.error]
  const translationError = [createAction.error, translationData.error]

  async function storeInfo() {
    setSaved(false)
    onSaved(await projectsApi.updateProject(slug, { book: info }))
    stored(info)
    setSaved(true)
    void preflightData.reload()
  }

  useUnsavedInput({
    dirty,
    busy: saveAction.busy,
    onSave: () => saveAction.attempt(storeInfo),
    onDiscard: discard,
    form: infoForm,
  })

  function saveInfo(e: FormEvent) {
    e.preventDefault()
    void saveAction.run(storeInfo)
  }

  async function download(fmt: ExportFormat) {
    await exportAction.run(async () => {
      const { blob, filename } = await bookApi.exportBook(slug, fmt)
      saveBlob(blob, filename)
    }, fmt)
  }

  const field = (key: keyof BookInfo) => ({
    value: (info[key] ?? '') as string | number,
    onChange: (e: { target: { value: string } }) =>
      edit({ [key]: key === 'copyright_year' ? (e.target.value ? Number(e.target.value) : null) : e.target.value }),
  })

  // Accepted suggestions go into the form without dropping unsaved edits of other fields
  function acceptSuggestions(updated: Project) {
    const accepted = Object.keys(changes(updated.book, project.book)) as (keyof BookInfo)[]
    onSaved(updated)
    if (accepted.length > 0) discard(...accepted)
    void preflightData.reload()
  }

  return (
    <div className="stack">
      <BookFinishedCard project={project} onSaved={onSaved} />
      {!project.translation_of && <PrefillCard project={project} onAccepted={acceptSuggestions} />}
      <section className="card">
        <h3>{t('book.info')}</h3>
        <form ref={infoForm} className="stack" onSubmit={saveInfo}>
          <div className="row">
            <label className="grow">
              {t('book.author')}
              <input {...field('author')} required />
            </label>
            <label>
              {t('book.year')}
              <input type="number" min={1900} max={2200} placeholder={String(currentYear)} {...field('copyright_year')} />
            </label>
          </div>
          <label>
            {t('book.subtitle')}
            <input {...field('subtitle')} />
          </label>
          <label>
            {t('book.imprint')}
            <textarea rows={4} placeholder={t('book.imprintPlaceholder')} {...field('imprint')} />
          </label>
          <label>
            {t('book.acknowledgements')}
            <textarea rows={3} {...field('acknowledgements')} />
          </label>
          <label>
            {t('book.aboutAuthor')}
            <textarea rows={3} {...field('about_author')} />
          </label>
          <div className="row">
            <button type="submit" disabled={saveAction.busy}>
              {t('common.save')}
            </button>
            {saved && !dirty && <span className="good">{t('common.saved')}</span>}
          </div>
          <ErrorMessage error={error} />
        </form>
      </section>

      <CoverCard
        project={project}
        onSaved={(saved) => {
          onSaved(saved)
          void preflightData.reload()
        }}
      />

      <BookReviewSection
        slug={slug}
        reviewAction={reviewAction}
        exportBusy={exportAction.busy}
        onReviewed={async () => {
          setReviews((n) => n + 1)
          await preflightData.reload()
        }}
      />

      <CraftBatchSection slug={slug} />

      {!project.translation_of && <FixQueue slug={slug} refreshKey={reviews} />}

      <ContentNotesCard slug={slug} />

      <AppendixCard slug={slug} />

      <section className="card stack" {...exportAnchor}>
        <h3>{t('book.export')}</h3>
        <p className="muted">{t('book.exportIntro')}</p>
        {preflight && (
          <>
            <p>{t('book.exportSummary', { chapters: preflight.chapters, words: fmt.number(preflight.words) })}</p>
            {preflight.words_min != null && (
              <p className="row">
                <span className="meter">
                  <span style={{ width: `${Math.min(100, (preflight.words / preflight.words_min) * 100)}%` }} />
                </span>
                <span className="muted">
                  {t('lengthLimits.progress', { words: fmt.number(preflight.words), min: fmt.number(preflight.words_min) })}
                </span>
              </p>
            )}
            {preflight.items.length > 0 && (
              <ul className="preflight">
                {preflight.items.map((item, i) => (
                  <li key={i} className={item.severity}>
                    <span className="badge">{t(`preflightSeverity.${item.severity}`)}</span>
                    {t(`errors.${item.code}`, item.params as Record<string, string>)}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        <div className="row">
          <button disabled={busy || !preflight?.ok} onClick={() => void download('docx')}>
            {exportAction.busyKey === 'docx' ? t('book.exporting') : t('book.exportDocx')}
          </button>
          <button className="secondary" disabled={busy || !preflight?.ok} onClick={() => void download('epub')}>
            {t('book.exportEpub')}
          </button>
          <button className="secondary" disabled={busy || !preflight?.ok} onClick={() => void download('md')}>
            {t('book.exportMd')}
          </button>
        </div>
        <p className="hint">{t('book.kindleHint')}</p>
        <ErrorMessage error={exportError} />
      </section>

      <PrintCard project={project} onSaved={onSaved} ready={!!preflight?.ok} />

      <AudiobookCard slug={slug} />

      <EditorImportCard slug={slug} />

      {hasTranslation && (
        <section className="card stack">
          <h3>{t('translation.englishEdition')}</h3>
          {translation ? (
            <p>
              <Link to={`/projects/${encodeURIComponent(translation.slug)}/translation`}>
                {t('translation.open')}
              </Link>
            </p>
          ) : (
            <>
              <p className="muted">{t('translation.createIntro')}</p>
              <div className="row">
                <button
                  className="secondary"
                  onClick={async () => {
                    const created = await createAction.run(() => translationApi.createTranslation(slug))
                    if (created) navigate(`/projects/${encodeURIComponent(created.slug)}/translation`)
                  }}
                >
                  {t('translation.create')}
                </button>
              </div>
            </>
          )}
          <ErrorMessage error={translationError} />
        </section>
      )}
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'book',
  labelKey: 'tabs.book',
  descKey: 'tabDesc.book',
  order: 70,
  group: 'review',
  icon: BookCheck,
  commands: [
    { id: 'export', labelKey: 'book.exportAction', descKey: 'book.exportIntro', icon: Download, target: 'book#export' },
    { id: 'cover', labelKey: 'covers.action', descKey: 'covers.actionDesc', icon: Image, target: 'book#cover' },
  ],
  render: ({ project, setProject }) => <BookTab project={project} onSaved={setProject} />,
}
