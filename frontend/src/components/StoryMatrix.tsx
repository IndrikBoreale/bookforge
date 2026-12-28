import { Grid3x3 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { outlineApi, type Outline } from '../outlineApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import StoryMatrixRegenerate, { type PlanState, type ReplaceProposals } from './StoryMatrixRegenerate'
import { setupCell, threadCell, type LaneCell } from './storyMatrixLanes'
import Collapsible from './ui/Collapsible'
import EmptyState from './ui/EmptyState'
import Skeleton from './ui/Skeleton'
import '../styles/storyOverview.css'

type Props = {
  slug: string
  /** The threads and setups of the outline tab: loaded again, the matrix follows */
  lists: unknown
  /** The stored outline: saved or proposed again, the matrix follows */
  outline: Outline | null
  plan: PlanState
  proposals: ReplaceProposals
}

const MARKS: Record<NonNullable<LaneCell['mark']>, string> = {
  opened: '○',
  developed: '●',
  resolved: '✓',
  due: '◌',
  planted: '▲',
  paid: '◆',
  payoff: '◇',
}

function Lane({ cell, label }: { cell: LaneCell; label: string }) {
  return (
    <td className="lane">
      {cell.line && <span className={`lane-line ${cell.line}${cell.planned ? ' planned' : ''}`} />}
      {cell.mark && (
        <span className={`lane-mark ${cell.mark}`} title={label} aria-label={label}>
          {MARKS[cell.mark]}
        </span>
      )}
    </td>
  )
}

/** M29: the book in one picture: who appears where, how threads run, which setups are still open. */
export default function StoryMatrix({ slug, lists, outline, plan, proposals }: Props) {
  const { t } = useTranslation()
  const { data, loading, error } = useApiData(() => outlineApi.storyMatrix(slug), [slug, lists, outline])
  const action = useAction()
  const derive = (instructions: string) =>
    action.run(() => proposals.replace(() => outlineApi.derivePlan(slug, instructions)))
  const chapters = data?.chapters ?? []
  const last = chapters.length ? chapters[chapters.length - 1].number : 0
  const max = Math.max(1, ...(data?.characters ?? []).flatMap((c) => Object.values(c.mentions)))
  const chapterLabel = (c: { number: number; title: string }) =>
    c.title ? t('storyOverview.matrix.chapterTitle', { n: c.number, title: c.title }) : t('storyOverview.matrix.chapterNumber', { n: c.number })
  const to = (n: number) => `/projects/${encodeURIComponent(slug)}/chapters/${n}`
  const mark = (kind: LaneCell['mark'], n: number) => (kind ? t(`storyOverview.matrix.mark.${kind}`, { n }) : '')
  const rowTitle = (title: string, proposed: boolean, overdue = false) =>
    [title, proposed && t('storyOverview.matrix.proposed'), overdue && t('storyOverview.matrix.overdue')].filter(Boolean).join(' · ')
  const group = (title: string) => (
    <tr className="matrix-group">
      <th scope="rowgroup" colSpan={chapters.length + 1}>
        <span>{title}</span>
      </th>
    </tr>
  )

  return (
    <Collapsible id="story-matrix" title={t('storyOverview.matrix.title')} tip={t('storyOverview.matrix.tip')} reasons={[!!action.error]} defaultOpen>
      {loading && !data && <Skeleton height={160} />}
      <ErrorMessage error={[action.error, error]} />
      {data && chapters.length === 0 && <EmptyState icon={Grid3x3} title={t('storyOverview.matrix.empty')} text={t('storyOverview.matrix.emptyHint')} />}
      {data && chapters.length > 0 && (
        <>
          <div className="matrix-scroll">
            <table className="story-matrix">
              <thead>
                <tr>
                  <th scope="col" className="matrix-corner">{t('storyOverview.matrix.chapter')}</th>
                  {chapters.map((c) => (
                    <th key={c.number} scope="col" className={c.written ? '' : 'unwritten'}>
                      {c.status ? (
                        <Link to={to(c.number)} title={chapterLabel(c)}>
                          {c.number}
                        </Link>
                      ) : (
                        <span title={`${chapterLabel(c)} · ${t('storyOverview.matrix.notCreated')}`}>{c.number}</span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.characters.length > 0 && group(t('storyOverview.matrix.characters'))}
                {data.characters.map((row) => (
                  <tr key={`c${row.entity_id}`}>
                    <th scope="row" title={row.name}>{row.name}</th>
                    {chapters.map((c) => {
                      const n = row.mentions[c.number] ?? 0
                      const state = row.states.includes(c.number)
                      const planned = row.planned.includes(c.number)
                      const label = [n ? t('storyOverview.matrix.mentions', { count: n }) : '', planned ? t('storyOverview.matrix.planned') : '', state ? t('storyOverview.matrix.state') : ''].filter(Boolean).join(' · ')
                      return (
                        <td key={c.number} className="heat-cell" title={label ? `${row.name}, ${chapterLabel(c)}: ${label}` : undefined}>
                          {n > 0 && <span className="heat" style={{ opacity: 0.18 + 0.82 * (n / max) }} />}
                          {planned && <span className="heat-planned" />}
                          {state && <span className="state-dot" />}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                {data.threads.length > 0 && group(t('storyOverview.matrix.threads'))}
                {data.threads.map((lane) => (
                  <tr key={`t${lane.id}`} className={lane.proposed ? 'proposed' : undefined}>
                    <th scope="row" title={rowTitle(lane.title, lane.proposed)}>{lane.title}</th>
                    {chapters.map((c) => {
                      const cell = threadCell(lane, c.number, last)
                      return <Lane key={c.number} cell={cell} label={mark(cell.mark, c.number)} />
                    })}
                  </tr>
                ))}
                {data.setups.length > 0 && group(t('storyOverview.matrix.setups'))}
                {data.setups.map((setup) => (
                  <tr key={`s${setup.id}`} className={`setup-${setup.status}${setup.overdue ? ' overdue' : ''}${setup.proposed ? ' proposed' : ''}`}>
                    <th scope="row" title={rowTitle(setup.description, setup.proposed, setup.overdue)}>
                      {setup.description}
                    </th>
                    {chapters.map((c) => {
                      const cell = setupCell(setup, c.number, last)
                      return <Lane key={c.number} cell={cell} label={mark(cell.mark, c.number)} />
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted matrix-legend">{t('storyOverview.matrix.legend')}</p>
        </>
      )}
      <StoryMatrixRegenerate key={slug} slug={slug} plan={plan} proposals={proposals} busy={action.busy} derive={derive} />
    </Collapsible>
  )
}
