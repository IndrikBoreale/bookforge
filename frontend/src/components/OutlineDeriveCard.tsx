import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, type DeriveResult } from '../outlineApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'
import InfoTip from './ui/InfoTip'

export default function DeriveCard({ slug, reload }: { slug: string; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [instructions, setInstructions] = useState('')
  const { run, busy, error } = useAction({ reload })
  const [result, setResult] = useState<DeriveResult | null>(null)

  async function derive() {
    if (!confirm(t('outline.confirmDerive'))) return
    setResult(null)
    // Report it only after the reload: the lists still show replaced proposals until then
    const derived = await run(() => outlineApi.derivePlan(slug, instructions))
    if (derived) setResult(derived)
  }

  return (
    <section className="card">
      <h3>
        {t('outline.deriveHeading')} <InfoTip text={t('outline.deriveTip')} />
      </h3>
      <p className="muted">{t('outline.deriveIntro')}</p>
      <ScriptGateHint slug={slug} />
      <div className="row">
        <label className="grow">
          {t('outline.instructions')}
          <input
            value={instructions}
            placeholder={t('outline.deriveInstructionsPlaceholder')}
            onChange={(e) => setInstructions(e.target.value)}
          />
        </label>
        <button disabled={busy} onClick={() => void derive()}>
          {busy ? t('outline.deriving') : t('outline.derive')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {result && (
        <p className="good" role="status">
          {t('outline.derived', { threads: result.new_threads, setups: result.new_setups })}
        </p>
      )}
    </section>
  )
}
