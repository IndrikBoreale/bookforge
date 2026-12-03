import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import { chaptersApi, type ChapterDetail, type DiffSegment } from '../chaptersApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import '../styles/diff.css'

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

type Props = {
  slug: string
  number: number
  content: string
  selection: { start: number; end: number } | null
  disabled: boolean
  /** True while a rewrite is streaming or waiting for accept/reject: the editor must not change. */
  onActiveChange: (active: boolean) => void
  onAccepted: (detail: ChapterDetail) => void
}

/** Select a passage in the editor and let Claude rewrite only that passage. */
export default function PassageRewrite({ slug, number, content, selection, disabled, onActiveChange, onAccepted }: Props) {
  const { t } = useTranslation()
  const [instruction, setInstruction] = useState('')
  // Frozen request while a rewrite runs, so later selection changes don't move it
  const [request, setRequest] = useState<{ content: string; start: number; end: number; instruction: string } | null>(null)
  const [streamText, setStreamText] = useState<string | null>(null)
  const [proposal, setProposal] = useState<string | null>(null)
  const [diff, setDiff] = useState<DiffSegment[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const abortRef = useRef<AbortController | null>(null)

  const active = request !== null
  useEffect(() => onActiveChange(active), [active, onActiveChange])
  useEffect(() => () => abortRef.current?.abort(), [])

  const selected = selection ? content.slice(selection.start, selection.end) : ''
  const selectedWords = countWords(selected)

  async function rewrite(req: { content: string; start: number; end: number; instruction: string }) {
    setError(null)
    setProposal(null)
    setDiff(null)
    setRequest(req)
    setStreamText('')
    setBusy(true)
    const controller = new AbortController()
    abortRef.current = controller
    let result: string | null = null
    try {
      await chaptersApi.streamPassage(slug, number, req, (event) => {
        if (event.type === 'text') setStreamText((s) => (s ?? '') + event.text)
        else if (event.type === 'done') result = event.text
        else if (event.type === 'error') setError(new ApiError(event.code, event.params))
      }, controller.signal)
    } catch (err) {
      if (!controller.signal.aborted) setError(err)
    } finally {
      abortRef.current = null
      setStreamText(null)
      setBusy(false)
    }
    if (result === null) {
      setRequest(null)
      return
    }
    setProposal(result)
    const original = req.content.slice(req.start, req.end).trim()
    chaptersApi.diffChapter(slug, number, { from_text: original, to_text: result }).then((r) => setDiff(r.segments)).catch(() => setDiff(null))
  }

  async function accept() {
    if (!request || proposal === null) return
    setBusy(true)
    setError(null)
    try {
      const detail = await chaptersApi.acceptPassage(slug, number, { ...request, replacement: proposal })
      setRequest(null)
      setProposal(null)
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
    setProposal(null)
    setDiff(null)
  }

  return (
    <div className="stack passage-rewrite">
      <h4>{t('passage.heading')}</h4>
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
              onClick={() => selection && void rewrite({ content, start: selection.start, end: selection.end, instruction })}
            >
              {t('passage.rewrite')}
            </button>
          </div>
        </>
      )}
      {active && streamText !== null && (
        <div className="live-text passage-live" aria-live="polite">
          {streamText || t('chapter.waiting')}
          <span className="cursor" />
        </div>
      )}
      {active && proposal !== null && (
        <>
          {request?.instruction && <p className="muted feedback">„{request.instruction}“</p>}
          {diff ? <DiffText segments={diff} mode="inline" /> : <div className="summary">{proposal}</div>}
          <div className="row">
            <button disabled={busy} onClick={() => void accept()}>{t('passage.accept')}</button>
            <button className="secondary" disabled={busy} onClick={() => request && void rewrite(request)}>{t('passage.again')}</button>
            <button className="danger" disabled={busy} onClick={reject}>{t('passage.reject')}</button>
          </div>
        </>
      )}
      {active && streamText !== null && (
        <div className="row">
          <button className="danger" onClick={reject}>{t('chapter.stop')}</button>
        </div>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}
