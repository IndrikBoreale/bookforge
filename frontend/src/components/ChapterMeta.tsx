import { useTranslation } from 'react-i18next'
import type { BookLanguage } from '../api'
import SceneBoard from './SceneBoard'

type Props = {
  number: number
  isTranslation: boolean
  locked: boolean
  /** Title, notes and scene plan can be edited (status planned) */
  planEditable: boolean
  /** The plan is approved and there is no text yet: it can be reopened */
  planApproved: boolean
  busy: string | null
  /** The approval runs: a translation's title cannot change until it is done */
  approving: boolean
  /** The plan is being approved: input typed now would be dropped */
  approvingPlan: boolean
  /** Claude writes the scene plan */
  generating: boolean
  dirtyMeta: boolean
  title: string
  setTitle: (value: string) => void
  brief: string
  setBrief: (value: string) => void
  beats: string
  setBeats: (value: string) => void
  /** Book language: the labels inside the scene plan (M29) */
  language: BookLanguage
  /** Original chapter of a translation project */
  source: { title: string; content: string } | null
  onSave: () => void
  onGenerateBeats: () => void
  onReopenPlan: () => void
}

/** Title, brief and scene plan of a chapter (M3.1; approved in the step bar); for translations
 * title and original text. */
export default function ChapterMeta(props: Props) {
  const { t } = useTranslation()
  const { number, locked, planEditable, busy, dirtyMeta, title, setTitle, brief, setBrief, beats, setBeats, source } = props

  if (props.isTranslation) {
    return (
      <div className="stack">
        <label>
          {t('chapters.label', { number })} · {t('chapters.title')}
          <input className="chapter-title" value={title} disabled={locked} readOnly={props.approving} onChange={(e) => setTitle(e.target.value)} />
        </label>
        {!locked && dirtyMeta && (
          <div className="row">
            <button className="secondary" disabled={!!busy} onClick={props.onSave}>
              {t('common.save')}
            </button>
          </div>
        )}
        {source && (
          <details className="source-text">
            <summary>
              {t('translation.original')}
              {source.title && `: ${source.title}`}
            </summary>
            <div className="summary">{source.content}</div>
          </details>
        )}
      </div>
    )
  }

  return (
    <div className="stack">
      <label>
        {t('chapters.label', { number })} · {t('chapters.title')}
        <input className="chapter-title" value={title} disabled={!planEditable} readOnly={props.approvingPlan} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        {t('chapters.brief')}
        <textarea rows={3} value={brief} disabled={!planEditable} readOnly={props.approvingPlan} onChange={(e) => setBrief(e.target.value)} placeholder={t('chapters.briefPlaceholder')} />
      </label>
      <SceneBoard beats={beats} setBeats={setBeats} editable={planEditable && !props.approvingPlan} generating={props.generating} language={props.language} placeholder={t('chapter.beatsPlaceholder')} />
      {props.planApproved && (
        <div className="row">
          <span className="muted">{t('chapter.planLocked')}</span>
          <button className="small secondary" disabled={!!busy} onClick={props.onReopenPlan}>
            {t('chapter.reopenPlan')}
          </button>
        </div>
      )}
      {planEditable && (
        <>
          <div className="row">
            <button className="secondary" disabled={!!busy} onClick={props.onGenerateBeats}>
              {busy === 'beats' ? t('common.working') : beats ? t('chapter.regenerateBeats') : t('chapter.generateBeats')}
            </button>
            <button className="secondary" disabled={!!busy || !dirtyMeta} onClick={props.onSave}>
              {t('common.save')}
            </button>
          </div>
          <p className="muted">{t('chapter.approvePlanIntro')}</p>
        </>
      )}
    </div>
  )
}
