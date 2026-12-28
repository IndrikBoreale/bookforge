import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { MessageCircleQuestion, X } from 'lucide-react'
import { clarifyApi } from '../clarifyApi'
import { useAction, useApiData } from '../useApi'
import { useLoss } from '../useLoss'
import ClarifyQuestion, { QUESTIONS } from './ClarifyQuestion'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'
import { useCostEstimate } from './useCosts'
import { draftContextChanged } from './useDraftContext'
import '../styles/clarify.css'
import InfoTip from './ui/InfoTip'

/** What the author should know of while the card is not in sight. */
export type QuestionState = { open: number; failed: boolean }

type Props = {
  slug: string
  number: number
  /** Claude writes the first draft, and the questions go with it. */
  locked: boolean
  onState: (state: QuestionState) => void
}

/** M26: Claude's clarifying questions for the chapter plan, answered before the first draft. */
export default function ClarifyCard({ slug, number, locked, onState }: Props) {
  const { t } = useTranslation()
  const questions = useApiData(() => clarifyApi.list(slug, number), [slug, number])
  const { run, attempt, busyKey, busy, error } = useAction<'ask' | 'answer'>({
    reload: async () => {
      await questions.reload()
      // Answers are part of the chapter context: refresh "What Claude sees"
      draftContextChanged(slug, number)
    },
  })
  const cost = useCostEstimate(slug, 'clarify', number)
  const loss = useLoss()
  const list = questions.data ?? []
  const open = list.filter((q) => !q.answer)
  const answered = list.filter((q) => q.answer)
  const asking = busyKey === 'ask'

  const waiting = open.length
  const failed = !!(error || questions.error)
  useEffect(() => {
    onState({ open: waiting, failed })
    return () => onState({ open: 0, failed: false })
  }, [waiting, failed, onState])

  async function ask() {
    if (!cost.confirmBudget(loss('replacesAnswer', QUESTIONS))) return
    await run(() => clarifyApi.ask(slug, number), 'ask')
  }

  return (
    <section className="card stack clarify-card">
      <div className="row spread">
        <h3 className="row">
          <MessageCircleQuestion size={18} aria-hidden />
          {t('clarify.title')}
          <InfoTip text={t('clarify.tip')} />
        </h3>
        <button className="secondary" disabled={busy || locked} onClick={() => void ask()}>
          {asking ? t('clarify.asking') : list.length ? t('clarify.askAgain') : t('clarify.ask')}
        </button>
      </div>
      {!list.length && !asking && <p className="muted">{t('clarify.intro')}</p>}
      {!asking && cost.hint}
      {asking && (
        <div className="clarify-thinking" aria-live="polite">
          <p className="muted">{t('clarify.thinking')}</p>
          <Skeleton lines={4} />
        </div>
      )}
      {open.length > 0 && (
        // Hidden, not gone, while Claude thinks: if that fails, the answers are still there
        <ol className="clarify-list" hidden={asking} inert={locked}>
          {open.map((q) => (
            <ClarifyQuestion
              key={q.id}
              question={q}
              busy={busy || locked}
              onAnswer={(data) => attempt(() => clarifyApi.answer(slug, number, q.id, data), 'answer')}
              onRemove={() => void run(() => clarifyApi.remove(slug, number, q.id))}
            />
          ))}
        </ol>
      )}
      {!asking && questions.data && list.length > 0 && open.length === 0 && (
        <p className="hint">{t('clarify.allAnswered')}</p>
      )}
      {answered.length > 0 && (
        <details className="clarify-answered">
          <summary>{t('clarify.answered', { count: answered.length })}</summary>
          <ul>
            {answered.map((q) => (
              <li key={q.id}>
                <span className="clarify-text">{q.question}</span>
                <span className="clarify-answer">→ {q.answer}</span>
                {q.target === 'bible' && (
                  <span className="badge">{t('clarify.inBible', { name: q.entity_name })}</span>
                )}
                <button
                  className="small secondary"
                  aria-label={t('clarify.remove')}
                  title={t('clarify.remove')}
                  disabled={busy}
                  onClick={() => void run(() => clarifyApi.remove(slug, number, q.id))}
                >
                  <X size={14} aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <ErrorMessage error={[error, questions.error]} />
    </section>
  )
}
