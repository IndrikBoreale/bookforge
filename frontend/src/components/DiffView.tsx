import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { chaptersApi, type DiffRequest, type DiffSegment, type VersionInfo } from '../chaptersApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import '../styles/diff.css'

export type DiffMode = 'inline' | 'side'

/** Renders prose diff segments, either inline or as two columns. */
export function DiffText({ segments, mode }: { segments: DiffSegment[]; mode: DiffMode }) {
  if (mode === 'inline') {
    return (
      <div className="diff-text">
        {segments.map((s, i) =>
          s.op === 'equal' ? <span key={i}>{s.text}</span> : s.op === 'delete' ? <del key={i}>{s.text}</del> : <ins key={i}>{s.text}</ins>,
        )}
      </div>
    )
  }
  return (
    <div className="diff-side">
      <div className="diff-text">
        {segments.map((s, i) => (s.op === 'equal' ? <span key={i}>{s.text}</span> : s.op === 'delete' ? <del key={i}>{s.text}</del> : null))}
      </div>
      <div className="diff-text">
        {segments.map((s, i) => (s.op === 'equal' ? <span key={i}>{s.text}</span> : s.op === 'insert' ? <ins key={i}>{s.text}</ins> : null))}
      </div>
    </div>
  )
}

const CURRENT = 'current'
const AUTO = 'auto'

type Props = {
  slug: string
  number: number
  versions: VersionInfo[]
  /** Text in the editor, possibly unsaved */
  content: string
}

/** Compare any two versions; default: latest Claude version vs. the current editor text. */
export default function DiffView({ slug, number, versions, content }: Props) {
  const { t } = useTranslation()
  const [from, setFrom] = useState(AUTO)
  const [to, setTo] = useState(CURRENT)
  const [mode, setMode] = useState<DiffMode>('inline')
  const [request, setRequest] = useState<{ slug: string; number: number; data: DiffRequest } | null>(null)

  useEffect(() => {
    const data: DiffRequest = {
      from_version: from === AUTO ? null : Number(from),
      to_version: to === CURRENT ? null : Number(to),
      to_text: to === CURRENT ? content : null,
    }
    // Debounce so typing in the editor doesn't fire a request per key
    const timer = setTimeout(() => setRequest({ slug, number, data }), 400)
    return () => clearTimeout(timer)
  }, [slug, number, from, to, content])

  const { data: result, error } = useApiData(
    () => (request ? chaptersApi.diffChapter(request.slug, request.number, request.data) : Promise.resolve(null)),
    [request],
  )

  const label = (v: VersionInfo) => `${t('chapter.version', { v: v.version })} · ${t(`versionKind.${v.kind}`)}`
  const changed = result?.segments.some((s) => s.op !== 'equal')

  return (
    <div className="stack">
      <div className="row diff-controls">
        <label>
          {t('diff.from')}
          <select value={from} onChange={(e) => setFrom(e.target.value)}>
            <option value={AUTO}>
              {t('diff.latestClaude')}
              {from === AUTO && result?.from_version ? ` (${t('chapter.version', { v: result.from_version })})` : ''}
            </option>
            {versions.map((v) => <option key={v.version} value={v.version}>{label(v)}</option>)}
          </select>
        </label>
        <label>
          {t('diff.to')}
          <select value={to} onChange={(e) => setTo(e.target.value)}>
            <option value={CURRENT}>{t('diff.currentText')}</option>
            {versions.map((v) => <option key={v.version} value={v.version}>{label(v)}</option>)}
          </select>
        </label>
        <div className="chips">
          {(['inline', 'side'] as const).map((m) => (
            <button key={m} className={`chip${mode === m ? ' active' : ''}`} onClick={() => setMode(m)}>
              {t(`diff.mode.${m}`)}
            </button>
          ))}
        </div>
      </div>
      {result && (
        <>
          <p className="muted">
            {changed ? t('diff.stats', { added: result.added_words, removed: result.removed_words }) : t('diff.noChanges')}
          </p>
          {changed && <DiffText segments={result.segments} mode={mode} />}
        </>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}
