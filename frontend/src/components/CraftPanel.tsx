import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { craftApi, type CraftMarker, type CraftMarkerKind, type CraftOverview, type CraftFinding } from '../craftApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import PacingChart from './CraftPacingChart'
import '../styles/craft.css'
import InfoTip from './ui/InfoTip'

type Props = {
  slug: string
  number: number
  content: string
  language: string
  locked: boolean
  // Saves unsaved editor text first so metrics and review see the current version.
  ensureSaved: () => Promise<string>
  onShow: (offset: number, length: number) => void
  onUseFeedback: (text: string) => void
}

const MARKER_KINDS: CraftMarkerKind[] = ['pov', 'filter_word', 'adverb', 'repetition', 'sentence_start']
const PERCENT = new Set(['dialogue_ratio', 'lexical_variety'])
const MARKERS_SHOWN = 60
// Deviation from the reference that is highlighted in the table.
const DEVIATION = 0.25

function fmt(key: string, value: number | null) {
  if (value === null) return '–'
  return PERCENT.has(key) ? `${Math.round(value * 100)} %` : value.toFixed(1)
}

function deviates(value: number, ref: number | null) {
  return ref !== null && ref > 0 && Math.abs(value - ref) / ref > DEVIATION
}

function snippet(content: string, offset: number, length: number) {
  const start = Math.max(0, offset - 40)
  const end = Math.min(content.length, offset + length + 40)
  return {
    before: (start > 0 ? '…' : '') + content.slice(start, offset).replace(/\s+/g, ' '),
    match: content.slice(offset, offset + length),
    after: content.slice(offset + length, end).replace(/\s+/g, ' ') + (end < content.length ? '…' : ''),
  }
}


export default function CraftPanel({ slug, number, content, language, locked, ensureSaved, onShow, onUseFeedback }: Props) {
  const { t } = useTranslation()
  const [data, setData] = useState<CraftOverview | null>(null)
  const [analyzed, setAnalyzed] = useState<string | null>(null)
  const { run, busy, busyKey, error } = useAction<'metrics' | 'review'>()
  const [markerKind, setMarkerKind] = useState<CraftMarkerKind | null>(null)

  async function load(kind: 'metrics' | 'review') {
    await run(async () => {
      const current = await ensureSaved()
      setData(kind === 'review' ? await craftApi.runCraftReview(slug, number) : await craftApi.getCraft(slug, number))
      setAnalyzed(current)
    }, kind)
  }

  const stale = analyzed !== null && analyzed !== content
  const [open, close] = language === 'de' ? ['„', '“'] : ['“', '”']

  function feedbackLine(f: CraftFinding) {
    const parts = [f.quote.trim() ? `${open}${f.quote.trim()}${close}: ${f.comment.trim()}` : f.comment.trim()]
    if (f.suggestion.trim()) parts.push(f.suggestion.trim())
    return `- ${parts.join(' ')}`
  }

  function markerMessage(m: CraftMarker) {
    const params = { ...m.message_params } as Record<string, string>
    if (m.kind === 'pov') {
      params.person = t(`craft.personIn.${params.person}`)
      params.expected = t(`craft.personIn.${params.expected}`)
    }
    return t(m.message_key, params)
  }

  const counts: Partial<Record<CraftMarkerKind, number>> = {}
  for (const m of data?.metrics.markers ?? []) counts[m.kind] = (counts[m.kind] ?? 0) + 1
  const markers: CraftMarker[] = (data?.metrics.markers ?? []).filter((m) => m.kind === markerKind).slice(0, MARKERS_SHOWN)
  const sceneReviews = new Map((data?.review?.scenes ?? []).map((s) => [s.index, s]))

  return (
    <div className="craft-panel stack">
      <div className="row">
        <button className="small secondary" disabled={busy} onClick={() => void load('metrics')}>
          {busyKey === 'metrics' ? t('craft.analyzing') : data ? t('craft.analyzeAgain') : t('craft.analyze')}
        </button>
        <button className="small" disabled={busy} onClick={() => void load('review')}>
          {busyKey === 'review' ? t('craft.reviewing') : data?.review ? t('craft.reviewAgain') : t('craft.review')}
        </button>
      </div>
      {!data && <p className="muted">{t('craft.intro')}</p>}
      <ErrorMessage error={error} />
      {data && (
        <>
          {(stale || data.review_stale) && <p className="hint warn">{t('craft.stale')}</p>}

          <h4>{t('craft.metricsHeading')}</h4>
          <div className="table-wrap">
            <table className="table craft-table">
              <thead>
                <tr>
                  <th></th>
                  <th>{t('craft.col.chapter')}</th>
                  <th>{t('craft.col.profile')}</th>
                  <th>{t('craft.col.book', { n: data.book_chapters })}</th>
                </tr>
              </thead>
              <tbody>
                {data.comparisons.map((c) => (
                  <tr key={c.key}>
                    <td>{t(`craft.metric.${c.key}`)}</td>
                    <td className={deviates(c.value, c.profile) || deviates(c.value, c.book) ? 'warn-cell' : ''}>{fmt(c.key, c.value)}</td>
                    <td>{fmt(c.key, c.profile)}</td>
                    <td>{fmt(c.key, c.book)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small-text">
            {t('craft.person', { person: t(`craft.personValue.${data.metrics.person}`) })} · {t('craft.deviationHint')}
          </p>

          <h4>{t('craft.chart.title')}</h4>
          <PacingChart data={data} />

          <h4>{t('craft.scenesHeading')}</h4>
          <div className="table-wrap">
            <table className="table craft-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>{t('craft.col.words')}</th>
                  <th>{t('craft.metric.dialogue_ratio')}</th>
                  <th>{t('craft.col.pov')}</th>
                  {data.review && <th>{t('craft.chart.tension')}</th>}
                  {data.review && <th>{t('craft.col.scene')}</th>}
                </tr>
              </thead>
              <tbody>
                {data.metrics.scenes.map((s) => {
                  const r = sceneReviews.get(s.index)
                  return (
                    <tr key={s.index}>
                      <td>
                        <button className="link" disabled={stale} onClick={() => onShow(s.offset, Math.min(s.length, 80))}>
                          {s.index}
                        </button>
                      </td>
                      <td>{s.word_count}</td>
                      <td>{Math.round(s.dialogue_ratio * 100)} %</td>
                      <td>
                        {t(`craft.personValue.${s.person}`)}
                        {s.viewpoint ? ` (${s.viewpoint})` : ''}
                      </td>
                      {data.review && <td>{r ? `${r.tension}/10 · ${t(`craft.pacing.${r.pacing}`)}` : '–'}</td>}
                      {data.review && (
                        <td className="small-text">
                          {r && (
                            <>
                              {r.goal && <div><strong>{t('craft.goal')}:</strong> {r.goal}</div>}
                              {r.conflict && <div><strong>{t('craft.conflict')}:</strong> {r.conflict}</div>}
                              {r.outcome && <div><strong>{t('craft.outcome')}:</strong> {r.outcome}</div>}
                              {r.note && <div className="muted">{r.note}</div>}
                            </>
                          )}
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <h4>{t('craft.markersHeading')}</h4>
          {data.metrics.markers.length === 0 ? (
            <p className="good">{t('craft.noMarkers')}</p>
          ) : (
            <>
              <div className="chips">
                {MARKER_KINDS.filter((k) => counts[k]).map((k) => (
                  <button key={k} className={markerKind === k ? 'chip active' : 'chip'} onClick={() => setMarkerKind(markerKind === k ? null : k)}>
                    {t(`craft.markerKind.${k}`)} ({counts[k]})
                  </button>
                ))}
              </div>
              {markers.length > 0 && (
                <ul className="issue-list">
                  {markers.map((m) => {
                    const s = snippet(content, m.offset, m.length)
                    return (
                      <li key={`${m.kind}-${m.offset}`} className={`issue craft-${m.kind}`}>
                        <div className="issue-head">
                          <span>{markerMessage(m)}</span>
                        </div>
                        <button className="issue-context link" disabled={stale} onClick={() => onShow(m.offset, m.length)} title={t('check.show')}>
                          {s.before}
                          <mark>{s.match}</mark>
                          {s.after}
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </>
          )}

          {data.review && (
            <>
              <h4>
                {t('craft.reviewHeading')} <InfoTip text={t('craft.reviewTip')} />
              </h4>
              {data.review.summary && <p>{data.review.summary}</p>}
              {data.review.findings.length > 0 && !locked && (
                <div className="row">
                  <button className="small secondary" onClick={() => onUseFeedback(data.review!.findings.map(feedbackLine).join('\n'))}>
                    {t('craft.useAllFeedback')}
                  </button>
                </div>
              )}
              <ul className="issue-list">
                {data.review.findings.map((f, i) => (
                  <li key={i} className={`issue severity-${f.severity}`}>
                    <div className="issue-head">
                      <span className="badge">{t(`craft.category.${f.category}`)}</span>
                      <span className="badge">{t(`craft.severity.${f.severity}`)}</span>
                    </div>
                    {f.quote.trim() &&
                      (f.offset !== null ? (
                        <button className="issue-context link" disabled={stale} onClick={() => onShow(f.offset!, f.length)} title={t('check.show')}>
                          <mark>{f.quote}</mark>
                        </button>
                      ) : (
                        <span className="issue-context">
                          {open}
                          {f.quote}
                          {close} <span className="small-text">({t('craft.notFound')})</span>
                        </span>
                      ))}
                    <span>{f.comment}</span>
                    {f.suggestion && <span className="muted">{f.suggestion}</span>}
                    {!locked && (
                      <div className="row">
                        <button className="small secondary" onClick={() => onUseFeedback(feedbackLine(f))}>
                          {t('craft.useFeedback')}
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  )
}
