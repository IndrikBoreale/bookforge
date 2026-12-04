import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { parseScenes } from './sceneFormat'
import { Check } from 'lucide-react'
import type { DraftPhase } from '../chaptersApi'
import { useFormat } from '../useFormat'
import type { DraftProgressState } from './useDraftProgress'
import '../styles/writingInsight.css'

const PHASES: DraftPhase[] = ['context', 'writing', 'saving', 'extracting']
const CHARS_PER_TOKEN = 3.5 // same rough rule as the backend estimate

/** Scenes of a scene plan: the titles of a scene board (M29), numbered or bulleted lines,
 * otherwise every non-empty line. */
function sceneLines(beats: string): string[] {
  const board = parseScenes(beats)
  if (board?.length) return board.map((s) => s.title)
  const lines = beats.split('\n').map((l) => l.trim()).filter(Boolean)
  const items = lines.filter((l) => /^(\d+[.)]|[-*•])\s+/.test(l))
  return (items.length ? items : lines).map((l) => l.replace(/^(\d+[.)]|[-*•])\s+/, ''))
}

function countWords(text: string) {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}

type Props = {
  progress: DraftProgressState
  streamText: string
  beats: string
  /** Estimated cost of the whole draft, if known */
  estimate?: number
}

/** Live writing view: phase stepper, scene plan with the current scene, live text and counters. */
export default function DraftProgress({ progress, streamText, beats, estimate }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])
  const current = progress.phase ? PHASES.indexOf(progress.phase) : -1
  const scenes = sceneLines(beats)
  const scene = Math.min(progress.scene, Math.max(scenes.length - 1, 0))
  const seconds = progress.startedAt ? Math.max(0, Math.round((now - progress.startedAt) / 1000)) : 0
  const elapsed = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

  return (
    <div className="draft-progress">
      <ol className="draft-steps">
        {PHASES.map((phase, i) => (
          <li key={phase} className={i < current ? 'done' : i === current ? 'active' : undefined}>
            <span className="draft-step-dot">{i < current && <Check size={12} aria-hidden />}</span>
            {t(`writingInsight.phases.${phase}`)}
          </li>
        ))}
      </ol>
      <div className="draft-body">
        {scenes.length > 1 && (
          <ol className="draft-scenes" aria-label={t('writingInsight.scenes')}>
            {scenes.map((text, i) => (
              <li
                key={i}
                className={current > 1 || i < scene ? 'done' : i === scene && current === 1 ? 'active' : undefined}
              >
                {text}
              </li>
            ))}
          </ol>
        )}
        <div className="live-text" aria-live="polite">
          {streamText || t('chapter.waiting')}
          <span className="cursor" />
        </div>
      </div>
      <p className="muted draft-counter">
        {t('writingInsight.live', {
          words: fmt.number(countWords(streamText)),
          tokens: fmt.number(Math.round(streamText.length / CHARS_PER_TOKEN)),
          elapsed,
        })}
        {estimate !== undefined && ` · ${t('writingInsight.estimateTotal', { cost: fmt.money(estimate) })}`}
      </p>
    </div>
  )
}
