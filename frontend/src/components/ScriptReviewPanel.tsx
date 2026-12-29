import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { scriptReviewApi, type Contradiction, type ScriptReview } from '../scriptReviewApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useFormat } from '../useFormat'
import type { QueuedJob } from '../useQueuedJob'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'

/** Scope of the author's own answers (`useLoss`). */
export const ANSWERS = 'script-review'

type Props = {
  slug: string
  review: ScriptReview | null
  analysis: Pick<QueuedJob, 'busy' | 'waiting'>
  /** The contradictions are being replaced: they take no answer until the new ones are there. */
  locked: boolean
  onAnalyze: () => void
  onChange: (review: ScriptReview) => void
}

export default function ScriptReviewPanel({ slug, review, analysis: task, locked, onAnalyze, onChange }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { attempt, error } = useAction()

  if (!review || review.status === 'no_script') return null
  const analysis = review.analysis
  const current = analysis && review.status !== 'stale' ? analysis : null
  const contradictions = current?.contradictions ?? []
  const open = contradictions.filter((c) => c.status === 'open')
  const done = contradictions.filter((c) => c.status !== 'open')
  const currentIds = new Set(contradictions.map((c) => c.id))
  const earlierDecisions = review.decisions.filter((d) => !currentIds.has(d.id))

  /** Shows the new review; rejects on failure. */
  const store = async (action: () => Promise<ScriptReview>) => onChange(await attempt(action))
  const run = (action: () => Promise<ScriptReview>) => store(action).catch(() => {}) // `error` shows it

  return (
    <section className="card script-review">
      <div className="row spread">
        <h3>
          {t('scriptReview.title')} <InfoTip text={t('scriptReview.tip')} />
        </h3>
        <button onClick={onAnalyze} disabled={task.busy}>
          {task.busy
            ? t(task.waiting ? 'ui.job.status.waiting' : 'scriptReview.analyzing')
            : analysis
              ? t('scriptReview.reanalyze')
              : t('scriptReview.analyze')}
        </button>
      </div>
      <p className={`hint status-${review.status}`} role="status">
        {t(`scriptReview.status.${review.status}`, { count: review.open_count })}
      </p>
      {analysis && (
        <p className="muted">
          {t('scriptReview.analyzedAt', {
            date: fmt.date(analysis.analyzed_at, 'medium'),
            files: analysis.files.join(', '),
          })}
        </p>
      )}
      <ErrorMessage error={error} />

      {current && (
        <>
          <h4>{t('scriptReview.contradictions', { count: contradictions.length })}</h4>
          {contradictions.length === 0 && <p className="muted">{t('scriptReview.noContradictions')}</p>}
          <ul className="contradiction-list">
            {open.map((c) => (
              <OpenContradiction
                key={c.id}
                item={c}
                locked={locked}
                onResolve={(resolution) =>
                  store(() => scriptReviewApi.resolveContradiction(slug, c.id, resolution))
                }
                onDismiss={() => run(() => scriptReviewApi.dismissContradiction(slug, c.id))}
              />
            ))}
            {done.map((c) => (
              <li key={c.id} className={`contradiction ${c.status}`}>
                <div className="entity-head">
                  <strong>{c.topic}</strong>
                  <span className={`badge contradiction-${c.status}`}>
                    {t(`scriptReview.state.${c.status}`)}
                  </span>
                </div>
                {c.status === 'resolved' && <p>{c.resolution}</p>}
                <button className="small" onClick={() => void run(() => scriptReviewApi.reopenContradiction(slug, c.id))}>
                  {t('scriptReview.reopen')}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {earlierDecisions.length > 0 && (
        <>
          <h4>{t('scriptReview.earlierDecisions')}</h4>
          <p className="muted">{t('scriptReview.earlierDecisionsHint')}</p>
          <ul className="contradiction-list">
            {earlierDecisions.map((d) => (
              <li key={d.id} className="contradiction resolved">
                <strong>{d.topic}</strong>
                <p>{d.resolution}</p>
                <button
                  className="danger small"
                  onClick={() => void run(() => scriptReviewApi.deleteScriptDecision(slug, d.id))}
                >
                  {t('scriptReview.withdraw')}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      {current && <Extraction slug={slug} review={review} onAdopted={() => void run(() => scriptReviewApi.getScriptReview(slug))} />}
    </section>
  )
}

function OpenContradiction({
  item,
  locked,
  onResolve,
  onDismiss,
}: {
  item: Contradiction
  locked: boolean
  /** Rejects if the answer could not be stored. */
  onResolve: (resolution: string) => Promise<void>
  onDismiss: () => Promise<void>
}) {
  const { t } = useTranslation()
  const [choice, setChoice] = useState<string>(item.options.length ? '0' : 'own')
  const { values, dirty, edit, discard, stored } = useEdits({ own: '' }, ({ own }) => own.trim())
  const { own } = values
  // Errors are shown by the parent panel; `run` only tracks `busy` here.
  const { run: act, attempt, busy: storing } = useAction()
  const busy = storing || locked
  const resolution = choice === 'own' ? own.trim() : (item.options[Number(choice)] ?? '')

  async function store() {
    await onResolve(resolution)
    stored(values)
  }

  useUnsavedInput({ dirty: dirty && choice === 'own', busy, onSave: () => attempt(store), onDiscard: discard, scope: ANSWERS })

  return (
    <li className="contradiction open">
      <div className="entity-head">
        <strong>{item.topic}</strong>
        <span className="badge contradiction-open">{t('scriptReview.state.open')}</span>
      </div>
      {item.explanation && <p>{item.explanation}</p>}
      {item.passages.map((p, i) => (
        <blockquote key={i}>
          {p.quote}
          {p.file && <span className="muted"> ({p.file})</span>}
        </blockquote>
      ))}
      <fieldset className="resolution-options" inert={busy}>
        <legend>{t('scriptReview.chooseResolution')}</legend>
        {item.options.map((option, i) => (
          <label key={i}>
            <input
              type="radio"
              name={`resolution-${item.id}`}
              checked={choice === String(i)}
              onChange={() => setChoice(String(i))}
            />
            {option}
          </label>
        ))}
        <label>
          <input
            type="radio"
            name={`resolution-${item.id}`}
            checked={choice === 'own'}
            onChange={() => setChoice('own')}
          />
          {t('scriptReview.ownResolution')}
        </label>
        {choice === 'own' && (
          <textarea
            rows={3}
            aria-label={t('scriptReview.ownResolution')}
            value={own}
            placeholder={t('scriptReview.ownPlaceholder')}
            onChange={(e) => edit({ own: e.target.value })}
          />
        )}
      </fieldset>
      <div className="row">
        <button disabled={busy || !resolution} onClick={() => void act(store)}>
          {t('scriptReview.resolve')}
        </button>
        <button className="secondary" disabled={busy} onClick={() => void act(onDismiss)}>
          {t('scriptReview.dismiss')}
        </button>
      </div>
    </li>
  )
}

function Extraction({
  slug,
  review,
  onAdopted,
}: {
  slug: string
  review: ScriptReview
  onAdopted: () => void
}) {
  const { t } = useTranslation()
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [notice, setNotice] = useState<string | null>(null)
  const { run, error } = useAction()
  const extraction = review.analysis!.extraction
  const missing = extraction.entities.filter((e) => !e.in_bible)

  function toggle(name: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  async function adopt() {
    const result = await run(() => scriptReviewApi.adoptScriptEntities(slug, [...selected]))
    if (!result) return
    setNotice(t('scriptReview.adopted', { created: result.created.length, skipped: result.skipped.length }))
    setSelected(new Set())
    onAdopted()
  }

  const lists: [string, string[]][] = [
    ['plotPoints', extraction.plot_points],
    ['timeline', extraction.timeline],
    ['worldRules', extraction.world_rules],
    ['openQuestions', extraction.open_questions],
  ]

  return (
    <div className="extraction">
      <h4>{t('scriptReview.extracted')}</h4>
      {extraction.summary && <p>{extraction.summary}</p>}

      <h4>{t('scriptReview.entities', { count: extraction.entities.length })}</h4>
      {extraction.entities.length === 0 ? (
        <p className="muted">{t('scriptReview.none')}</p>
      ) : (
        <>
          <ul className="entity-list">
            {extraction.entities.map((e) => (
              <li key={e.name}>
                <div className="entity-head">
                  {!e.in_bible && (
                    <input
                      type="checkbox"
                      aria-label={t('scriptReview.select', { name: e.name })}
                      checked={selected.has(e.name)}
                      onChange={() => toggle(e.name)}
                    />
                  )}
                  <strong>{e.name}</strong>
                  <span className="badge">{t(`entityType.${e.type}`)}</span>
                  {e.in_bible && <span className="badge status-ready">{t('scriptReview.inBible')}</span>}
                  {e.aliases.length > 0 && (
                    <span className="muted">{t('scriptReview.aliases', { aliases: e.aliases.join(', ') })}</span>
                  )}
                </div>
                {e.description && <p>{e.description}</p>}
              </li>
            ))}
          </ul>
          {missing.length > 0 && (
            <div className="row">
              <button
                className="secondary small"
                onClick={() => setSelected(new Set(missing.map((e) => e.name)))}
              >
                {t('scriptReview.selectAll')}
              </button>
              <button className="small" disabled={selected.size === 0} onClick={() => void adopt()}>
                {t('scriptReview.adopt', { count: selected.size })}
              </button>
            </div>
          )}
          {notice && <p className="muted">{notice}</p>}
          <ErrorMessage error={error} />
        </>
      )}

      {lists.map(([key, items]) => (
        <div key={key}>
          <h4>{t(`scriptReview.${key}`)}</h4>
          {items.length === 0 ? (
            <p className="muted">{t('scriptReview.none')}</p>
          ) : (
            <ul>
              {items.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  )
}
