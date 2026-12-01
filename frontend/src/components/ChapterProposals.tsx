import { useTranslation } from 'react-i18next'
import type { ChapterDetail } from '../chaptersApi'

type Props = {
  chapter: ChapterDetail
  locked: boolean
  busy: string | null
  onExtract: () => void
  onConfirm: (entityId: number) => void
  onReject: (entityId: number) => void
}

/** Story Bible entries Claude proposed from this chapter, to confirm or reject. */
export default function ChapterProposals({ chapter, locked, busy, onExtract, onConfirm, onReject }: Props) {
  const { t } = useTranslation()
  return (
    <section className="card stack">
      <div className="row spread">
        <h3>{t('chapter.proposals')}</h3>
        {!locked && (
          <button className="small secondary" disabled={!!busy} onClick={onExtract}>
            {busy === 'extract' ? t('chapter.working') : t('chapter.extractAgain')}
          </button>
        )}
      </div>
      {chapter.proposed_entities.length === 0 ? (
        <p className="muted">{locked ? t('chapter.proposalsDone') : t('chapter.noProposals')}</p>
      ) : (
        <>
          <p className="muted">{t('chapter.proposalsIntro')}</p>
          <ul className="entity-list">
            {chapter.proposed_entities.map((e) => (
              <li key={e.id} className="proposed">
                <div className="entity-head">
                  <span className="badge">{t(`entityType.${e.type}`)}</span>
                  <strong>{e.name}</strong>
                  {e.aliases.length > 0 && <span className="muted">({e.aliases.join(', ')})</span>}
                </div>
                {e.description && <p>{e.description}</p>}
                <div className="row">
                  <button className="small" onClick={() => onConfirm(e.id)}>{t('bible.confirm')}</button>
                  <button className="small danger" onClick={() => onReject(e.id)}>{t('chapter.reject')}</button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
