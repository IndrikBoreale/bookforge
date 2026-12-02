import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { outlineApi, type DeriveResult } from '../outlineApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import ScriptGateHint from './ScriptGateHint'

export default function DeriveCard({ slug, reload }: { slug: string; reload: () => Promise<void> }) {
  const { t } = useTranslation()
  const [instructions, setInstructions] = useState('')
  const { run, busy, error } = useAction()
  const [result, setResult] = useState<DeriveResult | null>(null)

  async function derive() {
    if (!confirm(t('outline.confirmDerive'))) return
    setResult(null)
    await run(async () => {
      setResult(await outlineApi.derivePlan(slug, instructions))
      await reload()
    })
  }

  return (
    <section className="card">
      <h3>{t('outline.deriveHeading')}</h3>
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
