import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api'
import type { AnswerRequest, AnswerTarget, Question } from '../clarifyApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'

/** Scope of the author's own answers (`useLoss`). */
export const QUESTIONS = 'questions'

type Props = {
  question: Question
  busy: boolean
  /** Rejects if the answer could not be stored; the card shows the error. */
  onAnswer: (data: AnswerRequest) => Promise<unknown>
  onRemove: () => void
}

/** One open question: answer options as chips, an own answer, and where the answer goes. */
export default function ClarifyQuestion({ question, busy, onAnswer, onRemove }: Props) {
  const { t } = useTranslation()
  const [choice, setChoice] = useState<string | null>(null)
  const { values, dirty, edit, discard, stored } = useEdits({ own: '' }, (v) => v.own.trim())
  const { own } = values
  // Only tracks whether this answer is being stored
  const { run, attempt, busy: saving } = useAction()
  const [target, setTarget] = useState<AnswerTarget>('note')
  const [entity, setEntity] = useState(question.entity_name ?? '')
  const answer = own.trim() || choice || ''
  const ready = !!answer && (target === 'note' || !!entity.trim())

  async function store() {
    if (!ready) throw new ApiError('leave.invalid', { field: t('clarify.entity') })
    await onAnswer({ answer, target, entity_name: target === 'bible' ? entity.trim() : undefined })
    stored(values)
  }

  useUnsavedInput({ dirty, busy: busy || saving, onSave: () => attempt(store), onDiscard: discard, temporary: true, scope: QUESTIONS })

  return (
    // It closes once the answer is stored: what is typed meanwhile would go with it
    <li className="clarify-question" inert={saving}>
      <p className="clarify-text">{question.question}</p>
      <div className="chips" role="radiogroup" aria-label={t('clarify.options')}>
        {question.options.map((option) => (
          <button
            key={option}
            type="button"
            role="radio"
            aria-checked={choice === option && !own.trim()}
            className={`chip${choice === option && !own.trim() ? ' active' : ''}`}
            onClick={() => {
              setChoice(option)
              discard()
            }}
          >
            {option}
          </button>
        ))}
      </div>
      <input
        value={own}
        onChange={(e) => edit({ own: e.target.value })}
        placeholder={t('clarify.ownAnswer')}
        aria-label={t('clarify.ownAnswer')}
        maxLength={2000}
      />
      <div className="row clarify-target">
        <div className="chips" role="radiogroup" aria-label={t('clarify.target')}>
          {(['note', 'bible'] as const).map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={target === value}
              className={`chip${target === value ? ' active' : ''}`}
              onClick={() => setTarget(value)}
            >
              {t(`clarify.targets.${value}`)}
            </button>
          ))}
        </div>
        {target === 'bible' && (
          <input
            value={entity}
            onChange={(e) => setEntity(e.target.value)}
            placeholder={t('clarify.entityPlaceholder')}
            aria-label={t('clarify.entity')}
            maxLength={120}
          />
        )}
      </div>
      <div className="row">
        <button
          className="small"
          disabled={busy || !ready}
          onClick={() => void run(store)}
        >
          {t('clarify.save')}
        </button>
        <button className="small secondary" disabled={busy} onClick={onRemove}>
          {t('clarify.skip')}
        </button>
      </div>
    </li>
  )
}
