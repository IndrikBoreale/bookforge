import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type StateCheckReport } from '../api'
import { ErrorMessage } from './ErrorMessage'

/** M12: checks a chapter against the recorded state as of the previous chapter. */
export default function StateCheckPanel({ slug, number }: { slug: string; number: number }) {
  const { t } = useTranslation()
  const [report, setReport] = useState<StateCheckReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function run() {
    setBusy(true)
    setError(null)
    try {
      setReport(await api.checkState(slug, number))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <div className="row spread">
        <span className="muted">{t('timeline.checkIntro')}</span>
        <button className="small secondary" disabled={busy} onClick={() => void run()}>
          {busy ? t('chapter.working') : t('timeline.check')}
        </button>
      </div>
      <ErrorMessage error={error} />
      {report &&
        (report.conflicts.length === 0 ? (
          <p className="good">{t('timeline.noConflicts')}</p>
        ) : (
          <ul className="issue-list">
            {report.conflicts.map((c, i) => (
              <li key={i} className={`issue severity-${c.severity}`}>
                <div className="issue-head">
                  <span className="badge">{t(`timeline.conflict.${c.category}`)}</span>
                  <span className="badge">{t(`severity.${c.severity}`)}</span>
                  <strong>{c.entity}</strong>
                </div>
                {c.quote && <blockquote>{c.quote}</blockquote>}
                <span>{c.explanation}</span>
                {c.suggestion && <span className="muted">→ {c.suggestion}</span>}
              </li>
            ))}
          </ul>
        ))}
    </div>
  )
}
