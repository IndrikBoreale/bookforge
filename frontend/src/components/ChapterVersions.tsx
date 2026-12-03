import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { chaptersApi, type ChapterDetail } from '../chaptersApi'
import DiffView from './DiffView'
import Collapsible from './ui/Collapsible'

type Props = {
  slug: string
  number: number
  chapter: ChapterDetail
  /** Text in the editor, possibly unsaved */
  content: string
  dirtyContent: boolean
  locked: boolean
  onRestore: (content: string) => void
  onError: (error: unknown) => void
}

/** Version history of a chapter with preview, restore and diff. */
export default function ChapterVersions({ slug, number, chapter, content, dirtyContent, locked, onRestore, onError }: Props) {
  const { t, i18n } = useTranslation()
  const [viewVersion, setViewVersion] = useState<{ version: number; content: string } | null>(null)
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })

  return (
    <Collapsible id="versions" title={t('chapter.versions')}>
      <ul className="version-list">
        {chapter.versions.map((v) => (
          <li key={v.version}>
            <button className="link" onClick={() => void chaptersApi.getVersion(slug, number, v.version).then(setViewVersion).catch(onError)}>
              {t('chapter.version', { v: v.version })}
            </button>
            <span className="badge">{t(`versionKind.${v.kind}`)}</span>
            <span className="muted">{dateFmt.format(new Date(v.created_at))} · {t('chapters.words', { n: v.word_count })}</span>
            {v.feedback && <span className="muted feedback">„{v.feedback}“</span>}
          </li>
        ))}
      </ul>
      {chapter.versions.length > 1 || dirtyContent ? (
        <details className="diff-details">
          <summary>{t('diff.heading')}</summary>
          <DiffView slug={slug} number={number} versions={chapter.versions} content={content} />
        </details>
      ) : null}
      {viewVersion && (
        <div className="stack version-preview">
          <div className="row spread">
            <strong>{t('chapter.version', { v: viewVersion.version })}</strong>
            <div className="row">
              {!locked && (
                <button className="small secondary" onClick={() => { onRestore(viewVersion.content); setViewVersion(null) }}>
                  {t('chapter.restore')}
                </button>
              )}
              <button className="small secondary" onClick={() => setViewVersion(null)}>{t('common.cancel')}</button>
            </div>
          </div>
          <pre className="preview">{viewVersion.content}</pre>
        </div>
      )}
    </Collapsible>
  )
}
