import { GitBranch } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import type { ProjectTab } from '../projectTab'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { variantsApi, type AdoptedVariant, type DiscardedVariant, type VariantInfo, type VariantOverview } from '../variantsApi'
import { ErrorMessage } from './ErrorMessage'
import EmptyState from './ui/EmptyState'
import InfoTip from './ui/InfoTip'
import Skeleton from './ui/Skeleton'
import VariantAdopted from './VariantAdopted'
import VariantAdoption from './VariantAdoption'
import VariantComparison from './VariantComparison'
import VariantUpdate from './VariantUpdate'
import { useMoney } from './useCosts'
import '../styles/variants.css'
import Intro from './ui/Intro'

function CreateForm({ slug, last }: { slug: string; last: number }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const chapters = useApiData(() => chaptersApi.listChapters(slug), [slug]).data ?? []
  const [title, setTitle] = useState('')
  const [start, setStart] = useState(last)
  const { run, busy, error } = useAction()

  function label(number: number) {
    const name = chapters.find((c) => c.number === number)?.title
    return t('chapters.label', { number }) + (name ? `: ${name}` : '')
  }

  async function create(e: FormEvent) {
    e.preventDefault()
    const variant = await run(() => variantsApi.create(slug, { title, branch_from: start }))
    if (variant) navigate(`/projects/${encodeURIComponent(variant.slug)}/chapters`)
  }

  return (
    <section className="card">
      <h3>
        {t('variants.new')} <InfoTip text={t('variants.newTip')} />
      </h3>
      <p className="muted">{t('variants.newIntro')}</p>
      <form className="stack" onSubmit={(e) => void create(e)}>
        <label>
          {t('variants.name')}
          <input
            required
            maxLength={200}
            placeholder={t('variants.namePlaceholder')}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label>
          {t('variants.from')}
          <select value={start} onChange={(e) => setStart(Number(e.target.value))}>
            {Array.from({ length: last }, (_, i) => i + 1).map((number) => (
              <option key={number} value={number}>
                {label(number)}
              </option>
            ))}
          </select>
        </label>
        <p className="muted small-text">{t('variants.fromHint')}</p>
        <div className="row">
          <button disabled={busy || !title.trim()}>{busy ? t('common.working') : t('variants.create')}</button>
        </div>
      </form>
      <ErrorMessage error={error} />
    </section>
  )
}

type VersionsProps = {
  project: Project
  data: VariantOverview
  onUpdated: (data: VariantOverview, variant: string) => void
  onDiscarded: (variant: string, result: DiscardedVariant) => void
}

function Versions({ project, data, onUpdated, onDiscarded }: VersionsProps) {
  const { t } = useTranslation()
  const { run, busy, busyKey, error } = useAction()
  const fmt = useFormat()
  const money = useMoney()
  const name = (slug: string, title: string) =>
    slug === project.slug ? (
      <>
        <strong>{title}</strong> <span className="badge">{t('variants.current')}</span>
      </>
    ) : (
      <Link to={`/projects/${encodeURIComponent(slug)}`}>{title}</Link>
    )

  async function discard({ slug, title, words }: VariantInfo) {
    if (!confirm(t('variants.discard.confirm', { title, words: fmt.number(words) }))) return
    const result = await run(() => variantsApi.discard(slug), slug)
    if (result) onDiscarded(slug, result)
  }

  return (
    <section className="card">
      <h3>{t('variants.heading')}</h3>
      <Intro textKey="variants.intro" />
      {data.variants.length === 0 ? (
        <EmptyState icon={GitBranch} title={t('variants.empty')} />
      ) : (
        <>
          <p>
            {t('variants.original')}:{' '}
            {data.original_title === null
              ? t('variants.originalMissing', { slug: data.original })
              : name(data.original, data.original_title)}
          </p>
          <table className="table variant-table">
            <thead>
              <tr>
                <th>{t('variants.name')}</th>
                <th>{t('variants.from')}</th>
                <th>{t('variants.progress')}</th>
                <th>{t('variants.words')}</th>
                <th>{t('variants.cost')}</th>
                <th>{t('variants.created')}</th>
                <th>{t('variants.actions')}</th>
              </tr>
            </thead>
            <tbody>
              {data.variants.map((v) => (
                <tr key={v.slug}>
                  <td>{name(v.slug, v.title)}</td>
                  <td data-label={t('variants.from')}>{t('chapters.label', { number: v.branch_from })}</td>
                  <td data-label={t('variants.progress')}>{t('variants.approvedOf', { approved: v.approved, chapters: v.chapters })}</td>
                  <td data-label={t('variants.words')}>{fmt.number(v.words)}</td>
                  <td data-label={t('variants.cost')}>{money(v.cost_usd)}</td>
                  <td data-label={t('variants.created')}>{fmt.date(v.branched_at, 'medium')}</td>
                  <td>
                    <div className="row">
                      {data.original_title !== null && (
                        <Link
                          to={{ search: `?${new URLSearchParams({ compare: v.slug })}` }}
                          aria-label={t('variants.compare.withNamed', { title: v.title })}
                        >
                          {t('variants.compare.with')}
                        </Link>
                      )}
                      {data.original_title !== null && (
                        <Link
                          to={{ search: `?${new URLSearchParams({ adopt: v.slug })}` }}
                          aria-label={t('variants.adopt.named', { title: v.title })}
                        >
                          {t('variants.adopt.run')}
                        </Link>
                      )}
                      <button
                        type="button"
                        className="small danger"
                        disabled={busy}
                        aria-label={t('variants.discard.named', { title: v.title })}
                        onClick={() => void discard(v)}
                      >
                        {busyKey === v.slug ? t('common.working') : t('variants.discard.run')}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small-text">{t('variants.costHint')}</p>
          <ErrorMessage error={error} />
          {data.variants.map((v) => v.changed.length > 0 && <VariantUpdate key={v.slug} variant={v} onUpdated={(next) => onUpdated(next, v.slug)} />)}
        </>
      )}
    </section>
  )
}

/** What the last click did; kept in the browser history, because discarding and adopting can lead to another project. */
type Notice = { updated?: string; discarded?: DiscardedVariant; adopted?: AdoptedVariant }

export default function VariantsTab({ project, setProject }: { project: Project; setProject: (project: Project) => void }) {
  const { t } = useTranslation()
  const { data, setData, reload, error } = useApiData(() => variantsApi.overview(project.slug), [project.slug])
  const navigate = useNavigate()
  const notice = useLocation().state as Notice | null
  const [params] = useSearchParams()
  const compare = params.get('compare')
  const adopting = data?.variants.find((v) => v.slug === params.get('adopt'))
  // A new number loads an open comparison again
  const [updates, setUpdates] = useState(0)
  if (!data) return error ? <ErrorMessage error={error} /> : <Skeleton />

  function show(state: Notice, comparing = compare) {
    void navigate({ search: comparing ? `?${new URLSearchParams({ compare: comparing })}` : '' }, { replace: true, state })
  }

  function updated(next: VariantOverview, slug: string) {
    setData(next)
    setUpdates((n) => n + 1)
    setProject({ ...project }) // the banner above the tabs names the changed chapters too
    show({ updated: next.variants.find((v) => v.slug === slug)?.title })
  }

  function discarded(slug: string, result: DiscardedVariant) {
    if (slug !== project.slug) {
      show({ discarded: result }, slug === compare ? null : compare)
      void reload()
    } else if (data?.original_title != null) {
      void navigate(`/projects/${encodeURIComponent(result.original)}/variants`, { replace: true, state: { discarded: result } })
    } else {
      void navigate('/', { replace: true })
    }
  }

  function adopted(result: AdoptedVariant) {
    // Everything on this page showed the replaced chapters
    setUpdates((n) => n + 1)
    if (result.original === project.slug) {
      setProject({ ...project })
      show({ adopted: result }, null)
      void reload()
    } else {
      void navigate(`/projects/${encodeURIComponent(result.original)}/variants`, { replace: true, state: { adopted: result } })
    }
  }

  return (
    <>
      <div role="status">
        {notice?.updated && <p className="hint">{t('variants.update.done', { title: notice.updated })}</p>}
        {notice?.discarded && <p className="hint variant-notice">{t('variants.discard.done', notice.discarded)}</p>}
        {notice?.adopted && <VariantAdopted result={notice.adopted} />}
      </div>
      <Versions project={project} data={data} onUpdated={updated} onDiscarded={discarded} />
      {adopting && <VariantAdoption key={`${adopting.slug} ${updates}`} variant={adopting.slug} onAdopted={adopted} />}
      {data.variants.some((v) => v.slug === compare) && <VariantComparison key={`${compare} ${updates}`} variant={compare!} />}
      {!project.variant_of && <CreateForm key={project.slug} slug={project.slug} last={data.last_branch} />}
    </>
  )
}

export const tab: ProjectTab = {
  path: 'variants',
  labelKey: 'tabs.variants',
  descKey: 'tabDesc.variants',
  order: 65,
  area: 'write',
  icon: GitBranch,
  visible: (project) => !project.translation_of,
  render: ({ project, setProject }) => <VariantsTab project={project} setProject={setProject} />,
}
