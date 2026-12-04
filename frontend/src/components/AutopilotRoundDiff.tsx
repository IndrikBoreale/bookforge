import { useTranslation } from 'react-i18next'
import type { AutopilotRound } from '../autopilotApi'
import { chaptersApi } from '../chaptersApi'
import { useApiData } from '../useApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'

type Props = { slug: string; number: number; round: AutopilotRound }

/** M27: what one autopilot round changed (its checked version against its rewrite). */
export default function AutopilotRoundDiff({ slug, number, round }: Props) {
  const { t } = useTranslation()
  const from = round.version
  const to = round.rewrite_version
  const diff = useApiData(
    () =>
      from != null && to != null && from !== to
        ? chaptersApi.diffChapter(slug, number, { from_version: from, to_version: to })
        : Promise.resolve(null),
    [slug, number, from, to],
  )
  if (from == null || to == null || from === to) {
    return <p className="muted">{t('autopilot.timeline.noChanges', { n: round.index })}</p>
  }
  return (
    <div className="stack ap-round-diff">
      <p className="muted">{t('autopilot.timeline.diffOf', { n: round.index, from, to })}</p>
      {diff.loading && <Skeleton lines={3} />}
      {diff.data && (
        <>
          <p className="muted">{t('diff.stats', { added: diff.data.added_words, removed: diff.data.removed_words })}</p>
          <DiffText segments={diff.data.segments} mode="inline" />
        </>
      )}
      <ErrorMessage error={diff.error} />
    </div>
  )
}
