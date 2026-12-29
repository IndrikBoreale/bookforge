import { ListChecks } from 'lucide-react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ENTITY_TYPES } from '../bibleApi'
import { bookImportApi, isReviewRunning, type ReviewResult } from '../bookImportApi'
import type { ProjectTab } from '../projectTab'
import { useAction } from '../useApi'
import { useImportReview } from '../useImportReview'
import { useJob } from '../useJob'
import { useUnsavedInput } from '../useUnsavedInput'
import '../styles/importReview.css'
import { ErrorMessage } from './ErrorMessage'
import ImportReviewAnalysis from './ImportReviewAnalysis'
import ImportReviewEntry from './ImportReviewEntry'
import Collapsible from './ui/Collapsible'
import EmptyState from './ui/EmptyState'
import Intro from './ui/Intro'
import Skeleton from './ui/Skeleton'

const POLL_MS = 3000

/** The answer with names for `skipped`. */
type Shown = Omit<ReviewResult, 'skipped'> & { skipped: string[] }

/** Everything an import proposes on one page, accepted with one click (M34). */
export default function ImportReviewTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const job = useJob({
    load: () => bookImportApi.review(slug),
    deps: [slug],
    isRunning: isReviewRunning,
    ms: POLL_MS,
    cost: { slug, action: 'import_consolidate', enabled: (found) => found.can_analyse && (!found.analysed_at || !!found.analysis_error) },
  })
  const { job: data, reload } = job
  const { run, busy, error } = useAction()
  const [result, setResult] = useState<Shown | null>(null)
  const review = useImportReview(data)
  const form = useRef<HTMLFormElement>(null)
  useUnsavedInput({ dirty: review.dirty, busy, onDiscard: review.discard, form })

  if (!data) return job.loading ? <Skeleton /> : <ErrorMessage error={job.error} />

  async function accept() {
    // A name that is missing opens its group
    if (!form.current?.reportValidity()) return
    setResult(null)
    const names = review.names()
    // A merged entry is one on the page, but several proposals for the backend
    const hidden = review.rows.filter((row) => !review.isSelected(row)).reduce((sum, row) => sum + Math.max(row.merged_from.length - 1, 0), 0)
    const done = await run(async () => {
      try {
        return await bookImportApi.applyReview(slug, review.decision())
      } finally {
        await reload() // After an error too: a part may be done
      }
    })
    if (!done) return
    setResult({ ...done, rejected: Math.max(done.rejected - hidden, 0), skipped: done.skipped.map((id) => names.get(id) ?? '') })
    review.discard()
  }

  // One group per kind of proposal
  const { rows } = review
  const groups = [
    ...ENTITY_TYPES.map((type) => ({ id: type as string, entries: rows.filter((row) => row.type === type && row.id > 0 && !row.minor) })),
    { id: 'series', entries: rows.filter((row) => row.id < 0) },
    { id: 'minor', entries: rows.filter((row) => row.minor) },
  ]
    .filter(({ entries }) => entries.length > 0)
    .map((group) => ({ ...group, title: t(`importReview.group.${group.id}`) }))
  const { selected, rejected } = review
  const open = rows.length + data.to_move > 0
  const offer = data.can_analyse && (!data.analysed_at || !!data.analysis_error)
  const label = selected > 0 ? 'accept' : rejected > 0 ? 'rejectAll' : 'move'

  return (
    <div className="stack import-review">
      <section className="card">
        {rows.length > 0 && <Intro textKey={data.in_series ? 'importReview.intro' : 'importReview.introBook'} />}
        {data.running && <p className="hint">{t('importReview.running')}</p>}
        <ErrorMessage error={[error, ...job.error]} />
        {result && <Result slug={slug} result={result} inSeries={data.in_series} />}
        {!open && !data.running && <EmptyState icon={ListChecks} title={t('importReview.empty')} />}
      </section>

      {offer && (
        <ImportReviewAnalysis
          review={data}
          busy={busy || job.busy}
          hint={job.hint}
          onStart={() => void job.start(() => bookImportApi.analyse(slug), job.setJob)}
        />
      )}

      <form ref={form} className="stack" inert={busy} onSubmit={(e) => e.preventDefault()}>
        {groups.map(({ id, title, entries }, i) => (
          <Collapsible
            key={id}
            id={`import-review-${id}`}
            title={title}
            defaultOpen={i === 0}
            state={t('importReview.selected', { selected: entries.filter(review.isSelected).length, total: entries.length })}
            unsaved={entries.some(review.changed)}
            actions={
              <div className="row">
                <button type="button" className="small secondary" aria-label={t('importReview.allOf', { group: title })} onClick={() => review.select(entries, true)}>
                  {t('importReview.all')}
                </button>
                <button type="button" className="small secondary" aria-label={t('importReview.noneOf', { group: title })} onClick={() => review.select(entries, false)}>
                  {t('importReview.none')}
                </button>
              </div>
            }
          >
            {(id === 'series' || id === 'minor') && <p className="muted">{t(`importReview.${id}Hint`)}</p>}
            <ul className="entity-list">
              {entries.map((entry) => (
                <ImportReviewEntry
                  key={entry.id}
                  entry={entry}
                  draft={review.draft(entry)}
                  selected={review.isSelected(entry)}
                  changed={review.changed(entry)}
                  onSelect={(on) => review.select([entry], on)}
                  onEdit={(patch) => review.edit(entry, patch)}
                  onReset={() => review.undo(entry)}
                  withType={id === 'series' || id === 'minor'}
                  onSeparate={() => review.separate(entry)}
                  onJoin={review.join}
                />
              ))}
            </ul>
          </Collapsible>
        ))}
      </form>

      {open && (
        <section className="card import-review-accept" aria-label={t('importReview.finish')}>
          <button type="button" disabled={busy || job.busy || data.running} onClick={() => void accept()}>
            {busy ? t('importReview.accepting') : t(`importReview.${label}`, { count: { accept: selected, rejectAll: rejected, move: data.to_move }[label] })}
          </button>
          {rejected > 0 && <p className="small-text">{t('importReview.rejects', { count: rejected })}</p>}
          {data.to_move > 0 && <p className="small-text muted">{t('importReview.toMove', { count: data.to_move })}</p>}
        </section>
      )}
    </div>
  )
}

function Result({ slug, result, inSeries }: { slug: string; result: Shown; inSeries: boolean }) {
  const { t } = useTranslation()
  const { accepted, rejected, moved, described, unchanged, kept, skipped } = result
  return (
    <div className="stack" role="status">
      <p className="hint">
        {t('importReview.done', { accepted, rejected })} {inSeries && moved.length > 0 && t('importReview.moved', { count: moved.length })}
      </p>
      {described.length > 0 && <p className="hint">{t('importReview.described', { names: described.join(', ') })}</p>}
      {unchanged.length > 0 && <p className="hint">{t('importReview.unchanged', { names: unchanged.join(', ') })}</p>}
      {skipped.length > 0 && <p className="hint warn">{t('importReview.skipped', { names: skipped.join(', ') })}</p>}
      {kept.length > 0 && (
        <p className="hint warn">
          {t('importReview.kept', { names: kept.join(', ') })}{' '}
          <Link to={`/projects/${encodeURIComponent(slug)}/bible`}>{t('importReview.openBible')}</Link>
        </p>
      )}
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'import-review',
  labelKey: 'tabs.importReview',
  descKey: 'tabDesc.importReview',
  order: 45,
  area: 'plan',
  icon: ListChecks,
  visible: (project) => project.imported,
  render: ({ slug }) => <ImportReviewTab slug={slug} />,
}
