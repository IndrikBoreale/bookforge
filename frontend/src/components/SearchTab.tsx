import { Search, SearchX } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { searchApi, type SearchHit, type SearchQuery, type SearchResult } from '../searchApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import EmptyState from './ui/EmptyState'
import type { ProjectTab } from '../projectTab'
import '../styles/search.css'
import Intro from './ui/Intro'

function byChapter(hits: SearchHit[]) {
  const groups = new Map<number, SearchHit[]>()
  for (const hit of hits) groups.set(hit.chapter, [...(groups.get(hit.chapter) ?? []), hit])
  return [...groups.entries()]
}

export default function SearchTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const action = useAction<'search' | 'replace'>()
  const [query, setQuery] = useState<SearchQuery>({ query: '', case_sensitive: false, whole_word: true })
  const [result, setResult] = useState<{ query: SearchQuery; data: SearchResult } | null>(null)
  const [replacement, setReplacement] = useState('')
  const [skipped, setSkipped] = useState<Set<number>>(new Set())
  const [notice, setNotice] = useState('')

  async function runSearch(q: SearchQuery) {
    const data = await action.run(() => searchApi.search(slug, q), 'search')
    if (data) {
      setResult({ query: q, data })
      setSkipped(new Set())
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    setNotice('')
    if (query.query.trim()) void runSearch(query)
  }

  const groups = result ? byChapter(result.data.hits) : []
  const selected = groups.filter(([n]) => !skipped.has(n))
  const approved = selected.filter(([, hits]) => hits[0].chapter_status === 'approved').map(([n]) => n)

  async function replace() {
    if (!result || selected.length === 0) return
    const warning = approved.length ? `\n\n${t('search.unlockWarning', { chapters: approved.join(', ') })}` : ''
    const question = t('search.confirmReplace', {
      query: result.query.query,
      replacement,
      count: selected.length,
    })
    if (!confirm(question + warning)) return
    const done = await action.run(
      () =>
        searchApi.replace(slug, {
          ...result.query,
          replacement,
          chapters: selected.map(([n]) => n),
        }),
      'replace',
    )
    if (done) {
      setNotice(t('search.replaced', { count: done.replaced, chapters: done.chapters.length }))
      await runSearch(result.query)
    }
  }

  function toggle(n: number) {
    setSkipped((prev) => {
      const next = new Set(prev)
      if (next.has(n)) next.delete(n)
      else next.add(n)
      return next
    })
  }

  const base = `/projects/${encodeURIComponent(slug)}/chapters`

  return (
    <section className="card stack search-tab">
      <Intro textKey="search.intro" />
      <form className="inline-form" onSubmit={submit}>
        <input
          aria-label={t('search.query')}
          placeholder={t('search.query')}
          maxLength={200}
          value={query.query}
          onChange={(e) => setQuery({ ...query, query: e.target.value })}
        />
        <button type="submit" disabled={action.busy || !query.query.trim()}>
          {action.busyKey === 'search' ? t('search.searching') : t('search.search')}
        </button>
      </form>
      <div className="row">
        <label className="inline">
          <input
            type="checkbox"
            checked={query.whole_word ?? true}
            onChange={(e) => setQuery({ ...query, whole_word: e.target.checked })}
          />
          {t('search.wholeWord')}
        </label>
        <label className="inline">
          <input
            type="checkbox"
            checked={query.case_sensitive ?? false}
            onChange={(e) => setQuery({ ...query, case_sensitive: e.target.checked })}
          />
          {t('search.caseSensitive')}
        </label>
      </div>
      {notice && <p className="hint">{notice}</p>}
      <ErrorMessage error={action.error} />

      {result && result.data.total === 0 && (
        <EmptyState icon={SearchX} title={t('search.nothing', { query: result.query.query })} />
      )}
      {result && result.data.total > 0 && (
        <>
          <p>
            {t('search.summary', { count: result.data.total, chapters: result.data.chapters })}
            {result.data.truncated && <span className="muted"> {t('search.truncated')}</span>}
          </p>
          <div className="inline-form search-replace">
            <input
              aria-label={t('search.replacement')}
              placeholder={t('search.replacement')}
              maxLength={200}
              value={replacement}
              onChange={(e) => setReplacement(e.target.value)}
            />
            <button className="secondary" disabled={action.busy || selected.length === 0} onClick={() => void replace()}>
              {action.busyKey === 'replace'
                ? t('search.replacing')
                : t('search.replaceIn', { count: selected.length })}
            </button>
          </div>
          {approved.length > 0 && <p className="hint warn">{t('search.unlockWarning', { chapters: approved.join(', ') })}</p>}
          <ul className="search-results">
            {groups.map(([n, hits]) => (
              <li key={n}>
                <label className="inline">
                  <input type="checkbox" checked={!skipped.has(n)} onChange={() => toggle(n)} />
                  <strong>
                    {t('search.chapter', { n })}
                    {hits[0].title && `: ${hits[0].title}`}
                  </strong>
                  {hits[0].chapter_status === 'approved' && <span className="badge">{t('search.approved')}</span>}
                </label>
                <ul>
                  {hits.map((hit) => (
                    <li key={hit.start}>
                      <Link to={`${base}/${n}?q=${encodeURIComponent(hit.match)}&at=${hit.start}`}>
                        <span className="muted">{hit.before}</span>
                        <mark>{hit.match}</mark>
                        <span className="muted">{hit.after}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'search',
  labelKey: 'tabs.search',
  descKey: 'tabDesc.search',
  order: 70,
  area: 'write',
  icon: Search,
  commands: [{ id: 'search', labelKey: 'search.action', icon: Search }],
  render: ({ slug }) => <SearchTab slug={slug} />,
}
