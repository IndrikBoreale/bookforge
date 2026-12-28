import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { DeriveResult } from '../outlineApi'
import ScriptGateHint from './ScriptGateHint'
import InfoTip from './ui/InfoTip'

export type ReplaceProposals = {
  /** Added to the question before new proposals: the author is editing one that would go. Or ''. */
  warning: string
  /** New proposals are on their way. */
  running: boolean
  /** Runs the request with both lists locked and then loads them. */
  replace: <T>(action: () => Promise<T>) => Promise<T>
}

/** The outline the matrix is planned from: missing (or not loaded yet), with unsaved edits, or saved. */
export type PlanState = 'none' | 'unsaved' | 'saved'

/** Claude plans the plot threads and setups of the matrix again, from script and outline. */
export default function StoryMatrixRegenerate({
  slug,
  plan,
  proposals,
  busy,
  derive,
}: {
  slug: string
  plan: PlanState
  proposals: ReplaceProposals
  busy: boolean
  /** Resolves with nothing if it failed; the card shows the error. */
  derive: (instructions: string) => Promise<DeriveResult | undefined>
}) {
  const { t } = useTranslation()
  const [instructions, setInstructions] = useState('')
  const [result, setResult] = useState<DeriveResult | null>(null)

  async function start() {
    if (!confirm([t('outline.confirmDerive'), proposals.warning].filter(Boolean).join('\n\n'))) return
    setResult(null)
    // Report it only after the reload: the lists still show replaced proposals until then
    const derived = await derive(instructions)
    if (derived) setResult(derived)
  }

  return (
    <div className="matrix-regenerate">
      <p className="muted">
        {t('outline.deriveIntro')} <InfoTip text={t('outline.deriveTip')} />
      </p>
      <ScriptGateHint slug={slug} />
      <div className="row">
        <label className="grow">
          {t('outline.deriveInstructions')}
          <input
            value={instructions}
            placeholder={t('outline.deriveInstructionsPlaceholder')}
            onChange={(e) => setInstructions(e.target.value)}
          />
        </label>
        <button disabled={busy || proposals.running || plan !== 'saved'} onClick={() => void start()}>
          {busy ? t('outline.deriving') : t('outline.derive')}
        </button>
      </div>
      {plan !== 'saved' && <p className="hint">{t(`outline.deriveNeeds.${plan}`)}</p>}
      {result && (
        <p className="good" role="status">
          {t('outline.derived', { threads: result.new_threads, setups: result.new_setups })}
        </p>
      )}
    </div>
  )
}
