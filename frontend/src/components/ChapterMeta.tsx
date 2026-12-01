import { useTranslation } from 'react-i18next'

type Props = {
  number: number
  isTranslation: boolean
  locked: boolean
  busy: string | null
  dirtyMeta: boolean
  title: string
  setTitle: (value: string) => void
  brief: string
  setBrief: (value: string) => void
  beats: string
  setBeats: (value: string) => void
  /** Original chapter of a translation project */
  source: { title: string; content: string } | null
  onSave: () => void
  onGenerateBeats: () => void
}

/** Title, brief and scene plan of a chapter; for translations title and original text. */
export default function ChapterMeta(props: Props) {
  const { t } = useTranslation()
  const { number, locked, busy, dirtyMeta, title, setTitle, brief, setBrief, beats, setBeats, source } = props

  if (props.isTranslation) {
    return (
      <section className="card stack">
        <label>
          {t('chapters.label', { number })} · {t('chapters.title')}
          <input value={title} disabled={locked} onChange={(e) => setTitle(e.target.value)} />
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
      </section>
    )
  }

  return (
    <section className="card stack">
      <label>
        {t('chapters.label', { number })} · {t('chapters.title')}
        <input value={title} disabled={locked} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        {t('chapters.brief')}
        <textarea rows={3} value={brief} disabled={locked} onChange={(e) => setBrief(e.target.value)} placeholder={t('chapters.briefPlaceholder')} />
      </label>
      <label>
        {t('chapter.beats')}
        <textarea rows={8} value={beats} disabled={locked} onChange={(e) => setBeats(e.target.value)} placeholder={t('chapter.beatsPlaceholder')} />
      </label>
      {!locked && (
        <div className="row">
          <button className="secondary" disabled={!!busy} onClick={props.onGenerateBeats}>
            {busy === 'beats' ? t('chapter.working') : beats ? t('chapter.regenerateBeats') : t('chapter.generateBeats')}
          </button>
          <button className="secondary" disabled={!!busy || !dirtyMeta} onClick={props.onSave}>
            {t('common.save')}
          </button>
        </div>
      )}
    </section>
  )
}
