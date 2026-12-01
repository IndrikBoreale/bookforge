import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type CraftMarker, type CraftMarkerKind, type CraftOverview, type CraftFinding } from '../api'
import { ErrorMessage } from './ErrorMessage'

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

function PacingChart({ data }: { data: CraftOverview }) {
  const { t } = useTranslation()
  const segments = data.metrics.segments
  const scenes = data.metrics.scenes
  const tension = new Map((data.review?.scenes ?? []).map((s) => [s.index, s.tension]))
  if (segments.length === 0) return null
  const width = 600
  const height = 160
  const pad = { left: 32, right: 32, top: 12, bottom: 24 }
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const total = Math.max(1, data.metrics.word_count)
  const maxLen = Math.max(10, ...segments.map((s) => s.sentence_length_mean))
  // Segments and scenes share one x axis: position in the chapter by word count.
  const centers = (counts: number[]) =>
    counts.map((n, i) => pad.left + ((counts.slice(0, i).reduce((a, b) => a + b, 0) + n / 2) / total) * innerW)
  const segX = centers(segments.map((s) => s.word_count))
  const barW = Math.max(4, innerW / segments.length - 4)
  const y = (v: number, max: number) => pad.top + innerH - (v / max) * innerH
  const line = segments.map((s, i) => `${segX[i].toFixed(1)},${y(s.sentence_length_mean, maxLen).toFixed(1)}`).join(' ')
  const sceneX = centers(scenes.map((s) => s.word_count))
  const tensionPoints = scenes
    .map((s, i) => (tension.has(s.index) ? `${sceneX[i].toFixed(1)},${y(tension.get(s.index)!, 10).toFixed(1)}` : null))
    .filter(Boolean)
    .join(' ')

  return (
    <figure className="craft-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t('craft.chart.title')}>
        <line x1={pad.left} x2={width - pad.right} y1={pad.top + innerH} y2={pad.top + innerH} className="axis" />
        {segments.map((s, i) => (
          <rect
            key={s.index}
            className="dialogue-bar"
            x={segX[i] - barW / 2}
            width={barW}
            y={y(s.dialogue_ratio, 1)}
            height={pad.top + innerH - y(s.dialogue_ratio, 1)}
          >
            <title>{t('craft.chart.segmentTip', { n: s.index, len: s.sentence_length_mean.toFixed(1), dialogue: Math.round(s.dialogue_ratio * 100) })}</title>
          </rect>
        ))}
        <polyline className="pace-line" points={line} />
        {segments.map((s, i) => (
          <circle key={s.index} className="pace-dot" cx={segX[i]} cy={y(s.sentence_length_mean, maxLen)} r={3} />
        ))}
        {tensionPoints && <polyline className="tension-line" points={tensionPoints} />}
        {scenes.map((s, i) =>
          tension.has(s.index) ? (
            <circle key={s.index} className="tension-dot" cx={sceneX[i]} cy={y(tension.get(s.index)!, 10)} r={4}>
              <title>{t('craft.chart.sceneTip', { n: s.index, tension: tension.get(s.index) })}</title>
            </circle>
          ) : null,
        )}
        {scenes.map((s, i) => (
          <text key={s.index} x={sceneX[i]} y={height - 6} textAnchor="middle" className="scene-label">
            {t('craft.scene', { n: s.index })}
          </text>
        ))}
        <text x={4} y={pad.top + 8} className="axis-label">{Math.round(maxLen)}</text>
        {tensionPoints && <text x={width - 4} y={pad.top + 8} textAnchor="end" className="axis-label">10</text>}
      </svg>
      <figcaption className="legend">
        <span className="key pace">{t('craft.chart.pace')}</span>
        <span className="key dialogue">{t('craft.chart.dialogue')}</span>
        {tensionPoints && <span className="key tension">{t('craft.chart.tension')}</span>}
      </figcaption>
    </figure>
  )
}

export default function CraftPanel({ slug, number, content, language, locked, ensureSaved, onShow, onUseFeedback }: Props) {
  const { t } = useTranslation()
  const [data, setData] = useState<CraftOverview | null>(null)
  const [analyzed, setAnalyzed] = useState<string | null>(null)
  const [busy, setBusy] = useState<'metrics' | 'review' | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [markerKind, setMarkerKind] = useState<CraftMarkerKind | null>(null)

  async function load(kind: 'metrics' | 'review') {
    setError(null)
    setBusy(kind)
    try {
      const current = await ensureSaved()
      setData(kind === 'review' ? await api.runCraftReview(slug, number) : await api.getCraft(slug, number))
      setAnalyzed(current)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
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
        <button className="small secondary" disabled={!!busy} onClick={() => void load('metrics')}>
          {busy === 'metrics' ? t('craft.analyzing') : data ? t('craft.analyzeAgain') : t('craft.analyze')}
        </button>
        <button className="small" disabled={!!busy} onClick={() => void load('review')}>
          {busy === 'review' ? t('craft.reviewing') : data?.review ? t('craft.reviewAgain') : t('craft.review')}
        </button>
      </div>
      {!data && <p className="muted">{t('craft.intro')}</p>}
      <ErrorMessage error={error} />
      {data && (
        <>
          {(stale || data.review_stale) && <p className="hint">{t('craft.stale')}</p>}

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
              <h4>{t('craft.reviewHeading')}</h4>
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
