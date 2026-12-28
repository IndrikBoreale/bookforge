import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import {
  marketingApi,
  type APlusModule,
  type CoverBrief,
  type CreativePart,
  type MarketingOverview,
} from '../marketingApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { useFormat } from '../useFormat'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

type Props = { slug: string; overview: MarketingOverview; onChange: (overview: MarketingOverview) => void }

const LIST_FIELDS = ['motifs', 'palette', 'conventions', 'avoid'] as const
const TEXT_FIELDS = ['mood', 'typography', 'composition'] as const
const EMPTY_BRIEF: CoverBrief = {
  mood: '',
  motifs: [],
  palette: [],
  typography: '',
  composition: '',
  conventions: [],
  avoid: [],
  image_prompt: '',
}

const lines = (text: string) => text.split('\n').map((l) => l.trim()).filter(Boolean)

function briefText(brief: CoverBrief, t: (key: string) => string) {
  const parts = [
    ...TEXT_FIELDS.map((f) => `${t(`marketing.cover.${f}`)}: ${brief[f]}`),
    ...LIST_FIELDS.map((f) => `${t(`marketing.cover.${f}`)}:\n${brief[f].map((x) => `- ${x}`).join('\n')}`),
    `${t('marketing.cover.image_prompt')}:\n${brief.image_prompt}`,
  ]
  return parts.join('\n\n')
}

/** Card with generate (with feedback), save and copy for one creative part. */
function CreativeCard({
  part,
  slug,
  overview,
  onChange,
  dirty,
  payload,
  copyText,
  state,
  onStored,
  onDiscard,
  children,
}: Props & {
  part: CreativePart
  dirty: boolean
  payload: () => object
  copyText: string
  /** What there is, for the heading; empty if nothing */
  state: string
  onStored: () => void
  onDiscard: () => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const action = useAction<'generate' | 'save'>()
  const [feedback, setFeedback] = useState('')
  const generatedAt = overview.texts.generated_at[part]

  async function generate() {
    const updated = await action.run(() => marketingApi.generateCreative(slug, part, feedback), 'generate')
    if (updated) {
      onChange(updated)
      onDiscard()
      setFeedback('')
    }
  }

  async function store() {
    onChange(await marketingApi.saveMarketing(slug, payload()))
    onStored()
  }

  useUnsavedInput({ dirty, busy: action.busy, onSave: () => action.attempt(store, 'save'), onDiscard })

  return (
    <Collapsible
      id={part === 'aplus' ? 'aplus' : 'cover-brief'}
      title={t(`marketing.field.${part}`)}
      state={state || t('marketing.stateEmpty')}
      tip={t(`marketing.tips.${part}`, { ...overview.limits })}
      unsaved={dirty}
      reasons={[!!action.error]}
      actions={
        <button
          type="button"
          className="secondary small"
          disabled={!copyText}
          onClick={() => void navigator.clipboard.writeText(copyText).catch(() => undefined)}
        >
          {t('marketing.copy')}
        </button>
      }
    >
      <p className="muted">{t(`marketing.help.${part}`)}</p>
      {children}
      <div className="row">
        <button type="button" disabled={action.busy || !dirty} onClick={() => void action.run(store, 'save')}>
          {action.busyKey === 'save' ? '…' : t('common.save')}
        </button>
        {dirty && <span className="hint warn">{t('marketing.unsaved')}</span>}
      </div>
      <div className="row">
        <input
          className="grow"
          placeholder={t('marketing.feedbackPlaceholder')}
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
        />
        <button type="button" className="secondary" disabled={action.busy || dirty} onClick={() => void generate()}>
          {action.busyKey === 'generate'
            ? t('marketing.generating')
            : generatedAt
              ? t('marketing.regenerate')
              : t('marketing.generate')}
        </button>
      </div>
      {generatedAt && <p className="muted">{t('marketing.generatedAt', { date: fmt.date(generatedAt, 'medium') })}</p>}
      <ErrorMessage error={action.error} />
    </Collapsible>
  )
}

export function CoverBriefCard({ slug, overview, onChange }: Props) {
  const { t } = useTranslation()
  const { values: brief, dirty, edit, discard, stored } = useEdits(overview.texts.cover_brief ?? EMPTY_BRIEF)

  return (
    <CreativeCard
      part="cover_brief"
      slug={slug}
      overview={overview}
      onChange={onChange}
      dirty={dirty}
      payload={() => ({ cover_brief: brief })}
      copyText={overview.texts.cover_brief ? briefText(brief, t) : ''}
      state={Object.values(overview.texts.cover_brief ?? {}).some((value) => value.length > 0) ? t('marketing.cover.state') : ''}
      onStored={() => stored(brief)}
      onDiscard={discard}
    >
      {TEXT_FIELDS.map((f) => (
        <label key={f}>
          {t(`marketing.cover.${f}`)}
          <textarea rows={2} value={brief[f]} onChange={(e) => edit({ [f]: e.target.value })} />
        </label>
      ))}
      {LIST_FIELDS.map((f) => (
        <label key={f}>
          {t(`marketing.cover.${f}`)}
          <textarea
            rows={3}
            placeholder={t('marketing.cover.onePerLine')}
            value={brief[f].join('\n')}
            onChange={(e) => edit({ [f]: lines(e.target.value) })}
          />
        </label>
      ))}
      <label>
        {t('marketing.cover.image_prompt')}
        <textarea rows={4} value={brief.image_prompt} onChange={(e) => edit({ image_prompt: e.target.value })} />
      </label>
    </CreativeCard>
  )
}

export function APlusCard({ slug, overview, onChange }: Props) {
  const { t } = useTranslation()
  const form = useEdits({ modules: overview.texts.aplus })
  const { modules } = form.values
  const limits = overview.limits
  const issues = overview.issues.aplus ?? []

  function edit(i: number, change: Partial<APlusModule>) {
    form.edit({ modules: modules.map((m, j) => (j === i ? { ...m, ...change } : m)) })
  }

  const copyText = modules
    .map((m) => `${m.headline}\n\n${m.text}\n\n[${t('marketing.aplus.image')}: ${m.image_idea}]`)
    .join('\n\n---\n\n')

  return (
    <CreativeCard
      part="aplus"
      slug={slug}
      overview={overview}
      onChange={onChange}
      dirty={form.dirty}
      payload={() => ({ aplus: modules })}
      copyText={copyText}
      state={[
        modules.length > 0 && t('marketing.aplus.state', { count: modules.length }),
        issues.length > 0 && t('marketing.aplus.stateIssues', { count: issues.length }),
      ].filter(Boolean).join(', ')}
      onStored={() => form.stored({ modules })}
      onDiscard={form.discard}
    >
      {modules.map((m, i) => (
        <fieldset key={i} className="stack">
          <legend>{t('marketing.aplus.module', { n: i + 1 })}</legend>
          <label>
            {t('marketing.aplus.headline')}
            <input value={m.headline} onChange={(e) => edit(i, { headline: e.target.value })} />
            <span className={m.headline.length > (limits.aplus_headline ?? 0) ? 'error' : 'muted'}>
              {`${m.headline.length} / ${limits.aplus_headline}`}
            </span>
          </label>
          <label>
            {t('marketing.aplus.text')}
            <textarea rows={4} value={m.text} onChange={(e) => edit(i, { text: e.target.value })} />
            <span className={m.text.length > (limits.aplus_text ?? 0) ? 'error' : 'muted'}>
              {`${m.text.length} / ${limits.aplus_text}`}
            </span>
          </label>
          <label>
            {t('marketing.aplus.image')}
            <input value={m.image_idea} onChange={(e) => edit(i, { image_idea: e.target.value })} />
          </label>
        </fieldset>
      ))}
      {issues.length > 0 && (
        <ul className="stack">
          {issues.map((issue, i) => (
            <li key={i} className="hint warn">
              {t(`marketing.issue.${issue.code}`, issue.params)}
            </li>
          ))}
        </ul>
      )}
    </CreativeCard>
  )
}
