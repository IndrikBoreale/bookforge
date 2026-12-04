import { useTranslation } from 'react-i18next'
import type { DiffSegment } from '../chaptersApi'
import { DiffText } from './DiffView'
import '../styles/diff.css'
import '../styles/clarify.css'

type Props = {
  /** Live text per variant while streaming, else null */
  streams: string[] | null
  /** Finished variants with their diff to the original (null while it loads) */
  proposals: { text: string; diff: DiffSegment[] | null }[]
  busy: boolean
  onAccept: (index: number) => void
}

/** M26: several rewrites of one passage side by side; the author takes one. */
export default function PassageVariants({ streams, proposals, busy, onAccept }: Props) {
  const { t } = useTranslation()
  const columns = streams ?? proposals.map((p) => p.text)
  return (
    <div className="passage-variants" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}>
      {columns.map((text, i) => (
        <section key={i} className="passage-variant">
          <h5>{t('passage.variantN', { n: i + 1 })}</h5>
          {streams ? (
            <div className="live-text passage-live" aria-live="polite">
              {text || t('chapter.waiting')}
              <span className="cursor" />
            </div>
          ) : proposals[i].diff ? (
            <DiffText segments={proposals[i].diff!} mode="inline" />
          ) : (
            <div className="summary">{text}</div>
          )}
          {!streams && (
            <button className="small" disabled={busy} onClick={() => onAccept(i)}>
              {t('passage.acceptVariant')}
            </button>
          )}
        </section>
      ))}
    </div>
  )
}
