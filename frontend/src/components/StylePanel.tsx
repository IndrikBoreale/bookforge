import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { styleModelApi, type ParagraphScore } from '../styleModelApi'
import { systemApi } from '../systemApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import RetrainHint from './RetrainHint'
import { useStyleFamily } from './useStyleFamily'
import type { BookLanguage, Genre } from '../api'

type Props = {
  slug: string
  language: BookLanguage
  genre?: Genre | null
  number: number
  content: string
  locked: boolean
  /** The approval runs: no replacement until it is done */
  frozen: boolean
  dirty: boolean
  onShow: (offset: number, length: number) => void
  onReplace: (original: string, replacement: string) => void
}

const SHOW = 8

export default function StylePanel({ slug, language, genre, number, content, locked, frozen, dirty, onShow, onReplace }: Props) {
  const { t } = useTranslation()
  // A failed health check counts as "style model unavailable", not as an error.
  const health = useApiData(() => systemApi.health(), [])
  // The main genre decides the style model family; only projects without a genre have none.
  const family = useStyleFamily(language, genre)
  const hasFamily = family !== null
  // null while the family or the health check is still loading
  const available =
    family === null ? false
    : family === undefined ? null
    : health.data ? health.data.style_models?.[family] === 'ok'
    : health.error ? false
    : null
  const [scores, setScores] = useState<ParagraphScore[] | null>(null)
  const [suggestions, setSuggestions] = useState<Record<number, string>>({})
  const { run, busy, busyKey, error } = useAction()

  async function score() {
    const result = await run(() => styleModelApi.styleScore(slug, number), 'score')
    if (!result) return
    setScores(result)
    setSuggestions({})
  }

  async function rewrite(p: ParagraphScore) {
    const result = await run(() => styleModelApi.styleRewrite(slug, p.text), `rw-${p.index}`)
    if (result) setSuggestions((s) => ({ ...s, [p.index]: result.text }))
  }

  const lowest = scores ? [...scores].sort((a, b) => a.score - b.score).slice(0, SHOW) : []
  const average = scores && scores.length ? scores.reduce((s, p) => s + p.score, 0) / scores.length : null

  return (
    <div className="stack">
      {!hasFamily && <p className="hint">{t('styleModel.panelNoFamily')}</p>}
      {hasFamily && available === false && <p className="hint warn">{t('styleModel.panelUnavailable')}</p>}
      <RetrainHint language={language} family={family} compact />
      <div className="row">
        <button className="small secondary" disabled={!available || busy || dirty} onClick={() => void score()}>
          {busyKey === 'score' ? t('common.working') : t('styleModel.score')}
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
                        <button className="small" disabled={frozen} onClick={() => onReplace(p.text, suggestions[p.index])}>
                          {t('styleModel.accept')}
                        </button>
                        <button className="small secondary" onClick={() => void rewrite(p)}>
                          {t('styleModel.again')}
                        </button>
                      </>
                    ) : (
                      <button className="small secondary" disabled={!available || busy} onClick={() => void rewrite(p)}>
                        {busyKey === `rw-${p.index}` ? t('common.working') : t('styleModel.rewrite')}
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
