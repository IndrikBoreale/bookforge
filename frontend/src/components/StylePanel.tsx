import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type ParagraphScore } from '../api'
import { ErrorMessage } from './ErrorMessage'

type Props = {
  slug: string
  number: number
  content: string
  locked: boolean
  dirty: boolean
  onShow: (offset: number, length: number) => void
  onReplace: (original: string, replacement: string) => void
}

const SHOW = 8

export default function StylePanel({ slug, number, content, locked, dirty, onShow, onReplace }: Props) {
  const { t } = useTranslation()
  const [available, setAvailable] = useState<boolean | null>(null)
  const [scores, setScores] = useState<ParagraphScore[] | null>(null)
  const [suggestions, setSuggestions] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    api.health().then((h) => setAvailable(h.style_model === 'ok')).catch(() => setAvailable(false))
  }, [])

  async function score() {
    setError(null)
    setBusy('score')
    try {
      setScores(await api.styleScore(slug, number))
      setSuggestions({})
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  async function rewrite(p: ParagraphScore) {
    setError(null)
    setBusy(`rw-${p.index}`)
    try {
      const result = await api.styleRewrite(slug, p.text)
      setSuggestions((s) => ({ ...s, [p.index]: result.text }))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  const lowest = scores ? [...scores].sort((a, b) => a.score - b.score).slice(0, SHOW) : []
  const average = scores && scores.length ? scores.reduce((s, p) => s + p.score, 0) / scores.length : null

  return (
    <div className="stack">
      {available === false && <p className="hint">{t('styleModel.panelUnavailable')}</p>}
      <div className="row">
        <button className="small secondary" disabled={!available || !!busy || dirty} onClick={() => void score()}>
          {busy === 'score' ? t('chapter.working') : t('styleModel.score')}
        </button>
        {dirty && <span className="muted small-text">{t('styleModel.saveFirst')}</span>}
      </div>
      {average !== null && <p>{t('styleModel.average', { score: Math.round(average) })}</p>}
      {lowest.length > 0 && (
        <ul className="issue-list">
          {lowest.map((p) => {
            const stillThere = content.includes(p.text)
            return (
              <li key={p.index} className="issue">
                <div className="issue-head">
                  <span className="score-bar">
                    <span style={{ width: `${p.score}%` }} />
                  </span>
                  <span>{t('styleModel.paragraphScore', { score: Math.round(p.score) })}</span>
                </div>
                <button className="issue-context link" disabled={!stillThere} onClick={() => onShow(p.offset, p.length)}>
                  {p.text.length > 220 ? `${p.text.slice(0, 220)}…` : p.text}
                </button>
                {suggestions[p.index] && (
                  <div className="suggestion-box">
                    <span className="muted small-text">{t('styleModel.suggestion')}</span>
                    <p>{suggestions[p.index]}</p>
                  </div>
                )}
                {!locked && stillThere && (
                  <div className="row">
                    {suggestions[p.index] ? (
                      <>
                        <button className="small" onClick={() => onReplace(p.text, suggestions[p.index])}>
                          {t('styleModel.accept')}
                        </button>
                        <button className="small secondary" onClick={() => void rewrite(p)}>
                          {t('styleModel.again')}
                        </button>
                      </>
                    ) : (
                      <button className="small secondary" disabled={!available || !!busy} onClick={() => void rewrite(p)}>
                        {busy === `rw-${p.index}` ? t('chapter.working') : t('styleModel.rewrite')}
                      </button>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      <ErrorMessage error={error} />
    </div>
  )
}
