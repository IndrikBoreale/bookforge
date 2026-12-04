import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { betaReadersApi, type BetaChapter, type ChapterFinding } from '../betaReadersApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'
import '../styles/betaReaders.css'

type Props = {
  slug: string
  number: number
  onShow: (offset: number, length: number) => void
  // Added issues appear in the chapter's issue list, so the chapter is reloaded
  onAdded: () => void
}

// Highlights are praise, not problems; open and dismissed findings are not added again
const addable = (f: ChapterFinding) =>
  f.category !== 'highlight' && f.offset != null && f.issue_status !== 'open' && f.issue_status !== 'dismissed'

/** Findings of the simulated beta readers for this chapter (M21), with "Add as issue" for the auto-fix. */
export default function BetaChapterPanel({ slug, number, onShow, onAdded }: Props) {
  const { t } = useTranslation()
  const [data, setData] = useState<BetaChapter | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const { run, busy, error } = useAction()

  const load = useCallback(() => {
    betaReadersApi.chapter(slug, number).then(setData).catch(() => setData(null))
  }, [slug, number])
  useEffect(load, [load])

  if (!data || data.reactions.length === 0) return null

  const add = async (fingerprints?: string[]) => {
    const result = await run(() => betaReadersApi.addIssues(slug, number, fingerprints))
    if (!result) return
    setNotice(
      t('betaReaders.chapter.added', { count: result.issue_ids.length }) +
        (result.skipped_dismissed ? ` ${t('betaReaders.chapter.skippedDismissed', { count: result.skipped_dismissed })}` : '') +
        (result.skipped_missing ? ` ${t('betaReaders.chapter.skippedMissing', { count: result.skipped_missing })}` : ''),
    )
    load()
    onAdded()
  }
  const open = data.findings.filter(addable)

  return (
    <Collapsible id="beta" title={t('betaReaders.chapter.heading')}>
      <p className="muted">{t('betaReaders.hypothesis')}</p>
      {data.outdated && <p className="warning">{t('betaReaders.chapter.outdated')}</p>}

      <ul className="issue-list">
        {data.reactions.map((r) => (
          <li key={r.persona_id}>
            <div className="beta-tags">
              <strong>{r.name}</strong>
              <span className="badge">{t('betaReaders.chapter.engagement', { value: r.engagement })}</span>
              <span className="badge">{t(`betaReaders.continue.${r.would_continue}`)}</span>
            </div>
            {r.impression && <p>{r.impression}</p>}
            {r.continue_reason && <p className="muted">{r.continue_reason}</p>}
          </li>
        ))}
      </ul>

      {data.findings.length > 0 && (
        <>
          <div className="row">
            <h4>{t('betaReaders.chapter.findings')}</h4>
            {open.length > 0 && (
              <button disabled={busy} onClick={() => void add()}>
                {t('betaReaders.chapter.addAll', { count: open.length })}
              </button>
            )}
          </div>
          <ol className="issue-list beta-findings">
            {data.findings.map((f, i) => (
              <li key={i} className={f.category === 'highlight' ? 'good' : undefined}>
                <div className="beta-tags">
                  <strong>{f.name}</strong>
                  <span className="badge">{t(`betaReaders.category.${f.category}`)}</span>
                  <span className="badge">{t(`betaReaders.severity.${f.severity}`)}</span>
                  {f.issue_status && <span className="badge">{t(`betaReaders.chapter.issue.${f.issue_status}`)}</span>}
                </div>
                {f.offset != null ? (
                  <button className="issue-context link" onClick={() => onShow(f.offset!, f.length ?? 0)} title={t('check.show')}>
                    {f.quote}
                  </button>
                ) : (
                  <blockquote title={t('betaReaders.chapter.quoteGone')}>{f.quote}</blockquote>
                )}
                {f.explanation && <p>{f.explanation}</p>}
                {addable(f) && (
                  <button disabled={busy} onClick={() => void add([f.fingerprint])}>
                    {t('betaReaders.chapter.add')}
                  </button>
                )}
              </li>
            ))}
          </ol>
        </>
      )}
      {notice && <p className="muted">{notice}</p>}
      <ErrorMessage error={error} />
    </Collapsible>
  )
}
