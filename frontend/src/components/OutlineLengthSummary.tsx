import { useTranslation } from 'react-i18next'
import type { Outline } from '../outlineApi'
import { useFormat } from '../useFormat'

/** Planned book length (sum of the chapter word targets) and the limits it misses. */
export default function OutlineLengthSummary({ length, dirty }: { length: Outline['length']; dirty: boolean }) {
  const { t } = useTranslation()
  const n = useFormat().number
  const chapters = (numbers: number[]) => numbers.join(', ')
  return (
    <div className="stack">
      <p className="muted">
        {t('outline.lengthTotal', { words: n(length.total), chapters: length.chapters })}
        {dirty && ` ${t('outline.lengthUnsaved')}`}
      </p>
      {length.issues.length > 0 && (
        <ul className="issue-list">
          {length.issues.map((issue) => (
            <li key={issue} className="hint warn">
              {t(`lengthLimits.issue.${issue}`, {
                short: chapters(length.short_chapters),
                long: chapters(length.long_chapters),
              })}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
