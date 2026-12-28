import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAction } from '../useApi'
import { voicesApi, type VoiceCheckResult } from '../voicesApi'
import { useChapter } from './chapterContext'
import { ErrorMessage } from './ErrorMessage'

/** Compares the chapter's dialogue with the voice profiles; findings join the open issues. */
export default function VoiceCheck() {
  const { t } = useTranslation()
  const { slug, number, busy: chapterBusy, ensureSaved, reloadChapter, track } = useChapter()
  const { run, busy, error } = useAction()
  // The latest one: the author may keep typing while Claude checks. None once the panel is
  // gone, e.g. because Claude rewrites the chapter: it would store the old text over the new one.
  const save = useRef<typeof ensureSaved | null>(null)
  useEffect(() => {
    save.current = ensureSaved
    return () => {
      save.current = null
    }
  })
  const [result, setResult] = useState<VoiceCheckResult | null>(null)

  async function check() {
    setResult(null)
    const checked = await track(() =>
      run(async () => {
        await ensureSaved()
        const found = await voicesApi.check(slug, number)
        // Saves what was typed while Claude checked; the reload below keeps newer input
        await save.current?.()
        return found
      }),
    )
    if (!checked) return
    setResult(checked)
    void reloadChapter()
  }

  return (
    <div className="stack">
      <div className="row spread">
        <span className="muted">{t('voices.checkIntro')}</span>
        <button className="small secondary" disabled={busy || !!chapterBusy} onClick={() => void check()}>
          {busy ? t('common.working') : t('voices.check')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {result && (
        <p className={result.findings ? 'hint warn' : 'good'}>
          {result.findings
            ? t('voices.found', { count: result.findings })
            : t('voices.nothing', { names: result.characters.join(', ') })}
        </p>
      )}
    </div>
  )
}
