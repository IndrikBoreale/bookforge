import { Grid3x3 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { outlineApi } from '../outlineApi'
import { useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import { setupCell, threadCell, type LaneCell } from './storyMatrixLanes'
import Collapsible from './ui/Collapsible'
import EmptyState from './ui/EmptyState'
import Skeleton from './ui/Skeleton'
import '../styles/storyOverview.css'

type Props = {
  slug: string
  /** Changes when the outline tab reloaded its threads and setups: the matrix follows */
  reloadKey: unknown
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
export default function StoryMatrix({ slug, reloadKey }: Props) {
  const { t } = useTranslation()
  const { data, loading, error } = useApiData(() => outlineApi.storyMatrix(slug), [slug, reloadKey])
  const chapters = data?.chapters ?? []
  const last = chapters.length ? chapters[chapters.length - 1].number : 0
  const max = Math.max(1, ...(data?.characters ?? []).flatMap((c) => Object.values(c.mentions)))
  const chapterLabel = (c: { number: number; title: string }) =>
    c.title ? t('storyOverview.matrix.chapterTitle', { n: c.number, title: c.title }) : t('storyOverview.matrix.chapterNumber', { n: c.number })
  const to = (n: number) => `/projects/${encodeURIComponent(slug)}/chapters/${n}`
  const mark = (kind: LaneCell['mark'], n: number) => (kind ? t(`storyOverview.matrix.mark.${kind}`, { n }) : '')
  const group = (title: string) => (
    <tr className="matrix-group">
      <th scope="rowgroup" colSpan={chapters.length + 1}>
        <span>{title}</span>
      </th>
    </tr>
  )

  return (
    <Collapsible id="story-matrix" title={t('storyOverview.matrix.title')} tip={t('storyOverview.matrix.tip')} defaultOpen>
      {loading && !data && <Skeleton height={160} />}
      <ErrorMessage error={error} />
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
                      <Link to={to(c.number)} title={chapterLabel(c)}>
                        {c.number}
                      </Link>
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
                      const label = [n ? t('storyOverview.matrix.mentions', { count: n }) : '', state ? t('storyOverview.matrix.state') : ''].filter(Boolean).join(' · ')
                      return (
                        <td key={c.number} className="heat-cell" title={label ? `${row.name}, ${chapterLabel(c)}: ${label}` : undefined}>
                          {n > 0 && <span className="heat" style={{ opacity: 0.18 + 0.82 * (n / max) }} />}
                          {state && <span className="state-dot" />}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                {data.threads.length > 0 && group(t('storyOverview.matrix.threads'))}
                {data.threads.map((lane) => (
                  <tr key={`t${lane.id}`}>
                    <th scope="row" title={lane.title}>{lane.title}</th>
                    {chapters.map((c) => {
                      const cell = threadCell(lane, c.number, last)
                      return <Lane key={c.number} cell={cell} label={mark(cell.mark, c.number)} />
                    })}
                  </tr>
                ))}
                {data.setups.length > 0 && group(t('storyOverview.matrix.setups'))}
                {data.setups.map((setup) => (
                  <tr key={`s${setup.id}`} className={`setup-${setup.status}${setup.overdue ? ' overdue' : ''}`}>
                    <th scope="row" title={setup.overdue ? `${setup.description} · ${t('storyOverview.matrix.overdue')}` : setup.description}>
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
    </Collapsible>
  )
}
