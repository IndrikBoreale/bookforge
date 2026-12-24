import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail, type DiffSegment } from '../chaptersApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import PassageVariants from './PassageVariants'
import '../styles/diff.css'
import '../styles/clarify.css'
import InfoTip from './ui/InfoTip'

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

type Request = { content: string; start: number; end: number; instruction: string; variants: number }
type Proposal = { text: string; diff: DiffSegment[] | null }

type Props = {
  slug: string
  number: number
  content: string
  selection: { start: number; end: number } | null
  disabled: boolean
  /** The approval runs: a finished rewrite can be accepted only after it. */
  frozen: boolean
  /** True while a rewrite is streaming or waiting for accept/reject: the editor must not change. */
  onActiveChange: (active: boolean) => void
  /** True while a request runs: the rewrite, or storing the accepted passage. */
  onBusyChange: (busy: boolean) => void
  onAccepted: (detail: ChapterDetail) => void
}

/** Select a passage in the editor and let Claude rewrite only that passage, in up to three variants (M26). */
export default function PassageRewrite({ slug, number, content, selection, disabled, frozen, onActiveChange, onBusyChange, onAccepted }: Props) {
  const { t } = useTranslation()
  const [instruction, setInstruction] = useState('')
  const [count, setCount] = useState(1)
  // Frozen request while a rewrite runs, so later selection changes don't move it
  const [request, setRequest] = useState<Request | null>(null)
  const [streams, setStreams] = useState<string[] | null>(null)
  const [proposals, setProposals] = useState<Proposal[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const abortRef = useRef<AbortController | null>(null)

  const active = request !== null
  useEffect(() => onActiveChange(active), [active, onActiveChange])
  useEffect(() => {
    onBusyChange(busy)
    return () => onBusyChange(false)
  }, [busy, onBusyChange])
  useEffect(() => () => abortRef.current?.abort(), [])

  const selected = selection ? content.slice(selection.start, selection.end) : ''
  const selectedWords = countWords(selected)

  async function rewrite(req: Request) {
    setError(null)
    setProposals(null)
    setRequest(req)
    setStreams(Array.from({ length: req.variants }, () => ''))
    setBusy(true)
    const controller = new AbortController()
    abortRef.current = controller
    // Set inside the event callback; an object, so TypeScript does not narrow it to null
    const out: { texts: string[] | null } = { texts: null }
    try {
      await chaptersApi.streamPassage(slug, number, req, (event) => {
        if (event.type === 'text') {
          const i = event.variant ?? 0
          setStreams((s) => s && s.map((text, j) => (j === i ? text + event.text : text)))
        } else if (event.type === 'done') out.texts = event.variants?.length ? event.variants : [event.text]
        else if (event.type === 'error') setError(new ApiError(event.code, event.params))
      }, controller.signal)
    } catch (err) {
      if (!controller.signal.aborted) setError(err)
    } finally {
      abortRef.current = null
      setStreams(null)
      setBusy(false)
    }
    const texts = out.texts
    if (texts === null) {
      setRequest(null)
      return
    }
    setProposals(texts.map((text) => ({ text, diff: null })))
    const original = req.content.slice(req.start, req.end).trim()
    texts.forEach((text, i) =>
      chaptersApi
        .diffChapter(slug, number, { from_text: original, to_text: text })
        .then((r) => setProposals((ps) => ps && ps.map((p, j) => (j === i ? { ...p, diff: r.segments } : p))))
        .catch(() => undefined),
    )
  }

  async function accept(index: number) {
    if (!request || !proposals) return
    setBusy(true)
    setError(null)
    try {
      const { variants: _variants, ...base } = request
      const detail = await chaptersApi.acceptPassage(slug, number, { ...base, replacement: proposals[index].text })
      setRequest(null)
      setProposals(null)
      setInstruction('')
      onAccepted(detail)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  function reject() {
    abortRef.current?.abort()
    setRequest(null)
    setProposals(null)
  }

  const several = (request?.variants ?? 1) > 1
  return (
    <div className="stack passage-rewrite">
      <h4>
        {t('passage.heading')} <InfoTip text={t('passage.tip')} />
      </h4>
      {!active && (
        <>
          <p className="muted">
            {selectedWords > 0 ? t('passage.selected', { n: selectedWords }) : t('passage.intro')}
          </p>
          <input
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder={t('passage.instructionPlaceholder')}
            disabled={disabled}
          />
          <div className="row">
            <button
              className="secondary"
              disabled={disabled || !selection || selectedWords === 0}
              onClick={() =>
                selection &&
                void rewrite({ content, start: selection.start, end: selection.end, instruction, variants: count })
              }
            >
              {t('passage.rewrite')}
            </button>
            <div className="chips passage-count" role="radiogroup" aria-label={t('passage.variants')}>
              {[1, 2, 3].map((n) => (
                <button
                  key={n}
                  type="button"
                  role="radio"
                  aria-checked={count === n}
                  className={`chip${count === n ? ' active' : ''}`}
                  disabled={disabled}
                  onClick={() => setCount(n)}
                >
                  {t('passage.variantCount', { count: n })}
                </button>
              ))}
            </div>
          </div>
          {count > 1 && <p className="hint">{t('passage.variantsHint', { count })}</p>}
        </>
      )}
      {active && several && (streams || proposals) && (
        <PassageVariants streams={streams} proposals={proposals ?? []} busy={busy || frozen} onAccept={(i) => void accept(i)} />
      )}
      {active && !several && streams !== null && (
        <div className="live-text passage-live" aria-live="polite">
          {streams[0] || t('chapter.waiting')}
          <span className="cursor" />
        </div>
      )}
      {active && !several && proposals !== null && (
        <>
          {request?.instruction && <p className="muted feedback">„{request.instruction}“</p>}
          {proposals[0].diff ? (
            <DiffText segments={proposals[0].diff} mode="inline" />
          ) : (
            <div className="summary">{proposals[0].text}</div>
          )}
        </>
      )}
      {active && proposals !== null && (
        <div className="row">
          {!several && (
            <button disabled={busy || frozen} onClick={() => void accept(0)}>{t('passage.accept')}</button>
          )}
          <button className="secondary" disabled={busy || frozen} onClick={() => request && void rewrite(request)}>{t('passage.again')}</button>
          <button className="danger" disabled={busy} onClick={reject}>{t('passage.reject')}</button>
        </div>
      )}
      {active && streams !== null && (
        <div className="row">
          <button className="danger" onClick={reject}>{t('chapter.stop')}</button>
        </div>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}
