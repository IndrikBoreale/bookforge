import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { AutopilotRun } from '../autopilotApi'
import { chaptersApi, type DiffResult } from '../chaptersApi'
import { useAction } from '../useApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'

export default function ResultDiff({ slug, number, run }: { slug: string; number: number; run: AutopilotRun }) {
  const { t } = useTranslation()
  const [diff, setDiff] = useState<DiffResult | null>(null)
  const action = useAction()
  const from = run.start_version
  const to = run.end_version
  if (from == null || to == null || from === to) return null

  async function load() {
    const result = await action.run(() => chaptersApi.diffChapter(slug, number, { from_version: from, to_version: to }))
    if (result) setDiff(result)
  }

  return (
    <div className="stack">
      {!diff && (
        <button className="small secondary" disabled={action.busy} onClick={() => void load()}>
          {t('autopilot.showDiff', { from, to })}
        </button>
      )}
      {diff && (
        <>
          <p className="muted">{t('diff.stats', { added: diff.added_words, removed: diff.removed_words })}</p>
          <DiffText segments={diff.segments} mode="inline" />
        </>
      )}
      <ErrorMessage error={action.error} />
    </div>
  )
}
