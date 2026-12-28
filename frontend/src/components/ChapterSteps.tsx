import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { ChapterStatus } from '../chaptersApi'

type Step = 'plan' | 'draft' | 'check' | 'approval'

const ORIGINAL: Step[] = ['plan', 'draft', 'check', 'approval']
// Translations have no plan, and their check is optional before approval
const TRANSLATION: Step[] = ['draft', 'approval']

/** The step a chapter is in; `done` once it is accepted. */
function currentStep(status: ChapterStatus, hasDraft: boolean, isTranslation: boolean): Step | 'done' {
  if (status === 'approved') return 'done'
  if (isTranslation) return hasDraft ? 'approval' : 'draft'
  if (status === 'planned') return 'plan'
  if (!hasDraft) return 'draft'
  return status === 'auto_checked' ? 'approval' : 'check'
}

type Props = {
  slug: string
  status: ChapterStatus
  isTranslation: boolean
  hasDraft: boolean
  busy: string | null
  autopilotRunning: boolean
  words: number
  target: number
  /** The plan has notes or scenes, so it can be approved */
  planReady: boolean
  onApprovePlan: () => void
  onWrite: () => void
  onCheck: () => void
  onApprove: () => void
}

/** Thin bar above the chapter: back link, Plan → Draft → Check → Approval, the words, and the current step's main action. */
export default function ChapterSteps(props: Props) {
  const { t } = useTranslation()
  const { slug, isTranslation, busy, autopilotRunning } = props
  const steps = isTranslation ? TRANSLATION : ORIGINAL
  const current = currentStep(props.status, props.hasDraft, isTranslation)
  const index = current === 'done' ? steps.length : steps.indexOf(current)
  const words = t('chapter.wordsOfTarget', { n: props.words, target: props.target })
  const blocked = !!busy || autopilotRunning

  const action =
    busy === 'draft'
      ? null
      : current === 'plan'
        ? { label: busy === 'plan' ? t('common.working') : t('chapter.approvePlan'), disabled: blocked || !props.planReady, onClick: props.onApprovePlan }
        : current === 'draft'
          ? isTranslation
            ? { label: busy === 'retranslate' ? t('common.working') : t('translation.translateNow'), disabled: blocked, onClick: props.onWrite }
            : { label: t('chapter.write'), disabled: blocked, onClick: props.onWrite }
          : current === 'check'
            ? { label: busy === 'check' ? t('check.running') : t('workspace.steps.runCheck'), disabled: blocked, onClick: props.onCheck }
            : current === 'approval'
              ? { label: busy === 'approve' ? t('common.working') : t('chapter.approve'), disabled: blocked, onClick: props.onApprove }
              : null

  return (
    <nav className="chapter-steps" aria-label={t('workspace.steps.label')}>
      <Link className="chapter-steps-back" to={`/projects/${encodeURIComponent(slug)}/chapters`}>
        ← {t('chapter.back')}
      </Link>
      <ol>
        {steps.map((step, i) => (
          <li key={step} title={t(`workspace.steps.${step}`)} className={i < index ? 'done' : i === index ? 'current' : undefined} aria-current={i === index ? 'step' : undefined}>
            {i < index && <Check size={12} aria-hidden />}
            <span className="chapter-steps-name">{t(`workspace.steps.${step}`)}</span>
          </li>
        ))}
      </ol>
      <span className="chapter-steps-words" title={words}>
        <span className="chapter-steps-words-full">{words}</span>
        <span className="chapter-steps-words-short" aria-hidden>
          {props.words}/{props.target}
        </span>
      </span>
      {current === 'done' ? (
        <span className="chapter-steps-done">{t('workspace.steps.done')}</span>
      ) : (
        action && (
          <button className="chapter-steps-action" disabled={action.disabled} onClick={action.onClick}>
            {action.label}
          </button>
        )
      )}
    </nav>
  )
}
