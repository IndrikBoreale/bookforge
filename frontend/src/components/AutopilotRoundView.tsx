import { useTranslation } from 'react-i18next'
import type { AutopilotRound } from '../autopilotApi'
import { useMoney } from './useCosts'

export default function RoundView({ round, last, onShow }: { round: AutopilotRound; last: boolean; onShow: (offset: number, length: number) => void }) {
  const { t } = useTranslation()
  const money = useMoney()
  return (
    <details className="diff-details" open={last}>
      <summary>
        {t('autopilot.round', { n: round.index })} · {t('autopilot.penalty', { value: round.penalty })} · {money(round.cost_usd)}
      </summary>
      <table className="autopilot-gates">
        <thead>
          <tr>
            <th>{t('autopilot.gate')}</th>
            <th>{t('autopilot.value')}</th>
            <th>{t('autopilot.limit')}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {round.gates.map((g) => (
            <tr key={g.key}>
              <td>{t(`autopilot.gates.${g.key}`)}</td>
              <td>{g.skipped ? '–' : g.value}</td>
              <td>{g.limit}</td>
              <td className={g.skipped ? 'muted' : g.passed ? 'good' : 'bad'}>
                {g.skipped ? t('autopilot.skipped') : g.passed ? '✓' : '✗'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {round.findings.length > 0 && (
        <>
          <h4>{t('autopilot.findings')}</h4>
          <ul className="issue-list">
            {round.findings.map((f, i) => (
              <li key={i}>
                <span className="badge">{t(`autopilot.source.${f.source}`)} · {t(`autopilot.severity.${f.severity}`)}</span>{' '}
                {f.comment}
                {last && f.offset !== null && f.offset !== undefined && (
                  <>
                    {' '}
                    <button className="small secondary" onClick={() => onShow(f.offset!, f.length)}>
                      {t('autopilot.show')}
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {round.open_notes.length > 0 && (
        <>
          <h4>{t('autopilot.openNotes')}</h4>
          <ul>
            {round.open_notes.map((note, i) => (
              <li key={i}>{note}</li>
            ))}
          </ul>
        </>
      )}
      {round.changes.length > 0 && (
        <>
          <h4>{t('autopilot.changes', { n: round.changes.length })}</h4>
          <ul className="issue-list">
            {round.changes.map((c, i) => (
              <li key={i} className="stack">
                <span className="muted">
                  {t(`autopilot.by.${c.by}`)}: {c.reasons.map((r) => (r === 'typography' ? t('autopilot.typographyFix') : r)).join(' · ')}
                </span>
                <span>
                  <del>{c.before}</del> <ins>{c.after}</ins>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  )
}
