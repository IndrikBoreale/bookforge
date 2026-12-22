import { Megaphone } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { type Project } from '../api'
import { marketingApi, MARKETING_FIELDS, type BlurbPlacement, type MarketingField, type MarketingTexts } from '../marketingApi'
import { projectsApi } from '../projectsApi'
import { useAction, useApiData } from '../useApi'
import { APlusCard, CoverBriefCard } from './MarketingCreative'
import { ErrorMessage } from './ErrorMessage'
import MarketingContentRating from './MarketingContentRating'
import type { ProjectTab } from '../projectTab'
import Skeleton from './ui/Skeleton'
import { useFormat } from '../useFormat'
import '../styles/marketing.css'
import InfoTip from './ui/InfoTip'

type Props = { project: Project; onSaved: (p: Project) => void }

// Tags KDP accepts in the description (see docs/kdp-marketing.md).
const ALLOWED_TAGS = new Set(['br', 'p', 'b', 'em', 'i', 'u', 'h4', 'h5', 'h6', 'ol', 'ul', 'li'])

/** Renders blurb HTML safely: only the KDP tags become elements, everything else is text. */
function renderNodes(nodes: NodeListOf<ChildNode>): ReactNode[] {
  return Array.from(nodes).map((node, i) => {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent
    if (node.nodeType !== Node.ELEMENT_NODE) return null
    const tag = (node as Element).tagName.toLowerCase()
    const children = renderNodes(node.childNodes)
    if (!ALLOWED_TAGS.has(tag)) return <span key={i}>{children}</span>
    if (tag === 'br') return <br key={i} />
    const Tag = tag as 'p'
    return <Tag key={i}>{children}</Tag>
  })
}

function BlurbPreview({ html }: { html: string }) {
  const doc = new DOMParser().parseFromString(html, 'text/html')
  return <div className="marketing-preview">{renderNodes(doc.body.childNodes)}</div>
}

function CopyButton({ text }: { text: string }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setCopied(false)
    }
  }
  return (
    <button type="button" className="secondary small" disabled={!text} onClick={() => void copy()}>
      {copied ? t('marketing.copied') : t('marketing.copy')}
    </button>
  )
}

function Counter({ length, max }: { length: number; max: number }) {
  return <span className={length > max ? 'error' : 'muted'}>{`${length} / ${max}`}</span>
}

export default function MarketingTab({ project, onSaved }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const slug = project.slug
  const { data: overview, setData: setOverview, error: loadError } = useApiData(() => marketingApi.getMarketing(slug), [slug])
  // Unsaved edits; null shows the saved texts.
  const [edited, setDraft] = useState<MarketingTexts | null>(null)
  const draft = edited ?? overview?.texts ?? null
  const dirty = edited !== null
  const [feedback, setFeedback] = useState<Partial<Record<MarketingField, string>>>({})
  const { run, busy, busyKey, error } = useAction<MarketingField | 'all' | 'save' | 'bio'>()
  const [saved, setSaved] = useState(false)

  if (!overview || !draft) return loadError ? <ErrorMessage error={loadError} /> : <Skeleton />

  const limits = overview.limits

  function edit(update: Partial<MarketingTexts>) {
    if (draft) setDraft({ ...draft, ...update })
    setSaved(false)
  }

  async function save() {
    if (!draft) return
    const o = await run(
      () =>
        marketingApi.saveMarketing(slug, {
          blurb: draft.blurb,
          tagline: draft.tagline,
          keywords: draft.keywords,
          categories: draft.categories,
          author_bio: draft.author_bio,
          excerpt: draft.excerpt,
          blurb_in_export: draft.blurb_in_export,
        }),
      'save',
    )
    if (!o) return
    setOverview(o)
    setDraft(null)
    setSaved(true)
  }

  async function generate(fields: MarketingField[], key: MarketingField | 'all') {
    setSaved(false)
    const o = await run(() => marketingApi.generateMarketing(slug, fields, key === 'all' ? '' : (feedback[key] ?? '')), key)
    if (!o) return
    setOverview(o)
    // Keep unsaved edits of the other fields
    setDraft((d) => {
      if (!d || key === 'all') return null
      const next = { ...d, generated_at: o.texts.generated_at }
      if (key === 'excerpt') next.excerpt_chapter = o.texts.excerpt_chapter
      return { ...next, [key]: o.texts[key] }
    })
    if (key !== 'all') setFeedback((f) => ({ ...f, [key]: '' }))
  }

  async function applyBioAsAbout() {
    if (!draft) return
    const updated = await run(
      () => projectsApi.updateProject(slug, { book: { ...project.book, about_author: draft.author_bio } }),
      'bio',
    )
    if (!updated) return
    onSaved(updated)
    setSaved(true)
  }

  const issues = (field: MarketingField) =>
    (overview.issues[field] ?? []).map((issue, i) => (
      <li key={i} className="hint">
        {t(`marketing.issue.${issue.code}`, issue.params)}
      </li>
    ))

  function section(field: MarketingField, body: ReactNode, copyText: string, tools?: ReactNode) {
    const generatedAt = draft?.generated_at[field]
    const list = issues(field)
    return (
      <section className="card stack" key={field}>
        <div className="row spread">
          <h3>{t(`marketing.field.${field}`)}</h3>
          <div className="row">
            {tools}
            <CopyButton text={copyText} />
          </div>
        </div>
        <p className="muted">{t(`marketing.help.${field}`, { ...limits })}</p>
        {body}
        {list.length > 0 && <ul className="stack">{list}</ul>}
        <div className="row">
          <input
            className="grow"
            placeholder={t('marketing.feedbackPlaceholder')}
            value={feedback[field] ?? ''}
            onChange={(e) => setFeedback({ ...feedback, [field]: e.target.value })}
          />
          <button
            type="button"
            className="secondary"
            disabled={busy || (field === 'excerpt' && !overview?.has_text)}
            onClick={() => void generate([field], field)}
          >
            {busyKey === field ? t('marketing.generating') : generatedAt ? t('marketing.regenerate') : t('marketing.generate')}
          </button>
        </div>
        {generatedAt && (
          <p className="muted">{t('marketing.generatedAt', { date: fmt.date(generatedAt, 'medium') })}</p>
        )}
      </section>
    )
  }

  const keywords = Array.from({ length: limits.keywords }, (_, i) => draft.keywords[i] ?? '')
  const categories = Array.from({ length: limits.categories }, (_, i) => draft.categories[i] ?? { path: '', reason: '' })

  function setKeyword(i: number, value: string) {
    const next = [...keywords]
    next[i] = value
    edit({ keywords: next })
  }

  function setCategory(i: number, update: Partial<{ path: string; reason: string }>) {
    const next = categories.map((c, j) => (j === i ? { ...c, ...update } : c))
    edit({ categories: next.filter((c) => c.path.trim() || c.reason.trim()) })
  }

  return (
    <div className="stack">
      <section className="card stack">
        <div className="row spread">
          <h3>
            {t('marketing.heading')} <InfoTip text={t('marketing.tip')} />
          </h3>
          <button
            type="button"
            disabled={busy || (!overview.has_summaries && !overview.has_text)}
            onClick={() => void generate([...MARKETING_FIELDS], 'all')}
          >
            {busyKey === 'all' ? t('marketing.generating') : t('marketing.generateAll')}
          </button>
        </div>
        <p className="muted">{t('marketing.intro', { marketplace: overview.marketplace })}</p>
        {!overview.has_summaries && <p className="hint">{t('marketing.noSummaries')}</p>}
        <p className="muted">{t('marketing.rulesHint')}</p>
        <ErrorMessage error={error} />
      </section>

      <MarketingContentRating slug={slug} rating={overview.content_rating} />

      {section(
        'blurb',
        <div className="stack">
          <textarea rows={10} value={draft.blurb} onChange={(e) => edit({ blurb: e.target.value })} />
          <div className="row spread">
            <Counter length={draft.blurb.length} max={limits.description} />
            <label className="row">
              {t('marketing.blurbInExport')}
              <select
                value={draft.blurb_in_export}
                onChange={(e) => edit({ blurb_in_export: e.target.value as BlurbPlacement })}
              >
                {(['none', 'front', 'back'] as const).map((v) => (
                  <option key={v} value={v}>
                    {t(`marketing.placement.${v}`)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {draft.blurb.trim() && (
            <>
              <h4>{t('marketing.preview')}</h4>
              <BlurbPreview html={draft.blurb} />
            </>
          )}
        </div>,
        draft.blurb,
      )}

      {section(
        'tagline',
        <div className="stack">
          <input value={draft.tagline} onChange={(e) => edit({ tagline: e.target.value })} />
          <Counter length={draft.tagline.length} max={limits.tagline} />
        </div>,
        draft.tagline,
      )}

      {section(
        'keywords',
        <div className="stack">
          {keywords.map((k, i) => (
            <div className="row" key={i}>
              <span className="muted">{i + 1}.</span>
              <input className="grow" value={k} onChange={(e) => setKeyword(i, e.target.value)} />
              <Counter length={k.length} max={limits.keyword} />
              <CopyButton text={k} />
            </div>
          ))}
        </div>,
        keywords.filter((k) => k.trim()).join('\n'),
      )}

      {section(
        'categories',
        <div className="stack">
          {categories.map((c, i) => (
            <div className="stack" key={i}>
              <div className="row">
                <span className="muted">{i + 1}.</span>
                <input
                  className="grow"
                  placeholder={t('marketing.categoryPath')}
                  value={c.path}
                  onChange={(e) => setCategory(i, { path: e.target.value })}
                />
                <CopyButton text={c.path} />
              </div>
              {c.reason && <span className="muted">→ {c.reason}</span>}
            </div>
          ))}
        </div>,
        categories
          .filter((c) => c.path.trim())
          .map((c) => c.path)
          .join('\n'),
      )}

      {section(
        'author_bio',
        <textarea rows={6} value={draft.author_bio} onChange={(e) => edit({ author_bio: e.target.value })} />,
        draft.author_bio,
        <button
          type="button"
          className="secondary small"
          disabled={busy || !draft.author_bio.trim()}
          onClick={() => void applyBioAsAbout()}
        >
          {t('marketing.useAsAbout')}
        </button>,
      )}

      {section(
        'excerpt',
        <div className="stack">
          {draft.excerpt_chapter && (
            <p className="muted">{t('marketing.excerptFrom', { number: draft.excerpt_chapter })}</p>
          )}
          <textarea rows={12} value={draft.excerpt} onChange={(e) => edit({ excerpt: e.target.value })} />
          <span className="muted">{t('marketing.words', { count: draft.excerpt.split(/\s+/).filter(Boolean).length })}</span>
        </div>,
        draft.excerpt,
      )}

      <div className="row marketing-save">
        <button type="button" disabled={busy || !dirty} onClick={() => void save()}>
          {busyKey === 'save' ? '…' : t('common.save')}
        </button>
        {dirty && <span className="hint">{t('marketing.unsaved')}</span>}
        {saved && !dirty && <span className="good">{t('common.saved')}</span>}
      </div>

      <CoverBriefCard slug={slug} overview={overview} onChange={setOverview} />
      <APlusCard slug={slug} overview={overview} onChange={setOverview} />
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'marketing',
  labelKey: 'tabs.marketing',
  descKey: 'tabDesc.marketing',
  order: 80,
  group: 'publish',
  icon: Megaphone,
  render: ({ project, setProject }) => <MarketingTab project={project} onSaved={setProject} />,
}
