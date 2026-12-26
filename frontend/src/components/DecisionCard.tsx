import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { GitFork } from 'lucide-react'
import { useUnsavedInput } from '../useUnsavedInput'
import { decisionScope } from './chapterContext'
import '../styles/clarify.css'

type Props = {
  issueId: number
  options: string[]
  /** The decision of a fix that did not work out: still there to try again. */
  initial: string
  disabled: boolean
  /** Fix the chapter with the chosen resolution */
  onDecide: (choice: string) => void
}

/** M26: ways to resolve a finding as choices; the chosen one becomes the instruction of the fix. */
export default function DecisionCard({ issueId, options, initial, disabled, onDecide }: Props) {
  const { t } = useTranslation()
  const [choice, setChoice] = useState<string | null>(options.includes(initial) ? initial : null)
  const [own, setOwn] = useState(options.includes(initial) ? '' : initial)
  const decision = own.trim() || choice || ''
  // Only the fix takes it along, and that is written by Claude: nothing else stores it
  useUnsavedInput({ dirty: !!own.trim(), onDiscard: () => setOwn(''), temporary: true, scope: decisionScope(issueId) })

  return (
    <div className="decision-card">
      <p className="decision-head">
        <GitFork size={15} aria-hidden />
        {t('clarify.decide')}
      </p>
      <div className="decision-options" role="radiogroup" aria-label={t('clarify.decide')}>
        {options.map((option, i) => {
          const active = choice === option && !own.trim()
          return (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={active}
              className={`decision-option${active ? ' active' : ''}`}
              onClick={() => {
                setChoice(option)
                setOwn('')
              }}
            >
              <span className="decision-letter" aria-hidden>
                {String.fromCharCode(65 + i)}
              </span>
              {option}
            </button>
          )
        })}
      </div>
      <input
        value={own}
        onChange={(e) => setOwn(e.target.value)}
        placeholder={t('clarify.ownDecision')}
        aria-label={t('clarify.ownDecision')}
        maxLength={1000}
      />
      <div className="row">
        <button className="small" disabled={disabled || !decision} onClick={() => onDecide(decision)}>
          {t('clarify.fixWithDecision')}
        </button>
      </div>
    </div>
  )
}
