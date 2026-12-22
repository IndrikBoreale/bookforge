import { GitBranch } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import type { Project } from '../api'
import { chaptersApi } from '../chaptersApi'
import type { ProjectTab } from '../projectTab'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { variantsApi, type VariantOverview } from '../variantsApi'
import { ErrorMessage } from './ErrorMessage'
import EmptyState from './ui/EmptyState'
import InfoTip from './ui/InfoTip'
import Skeleton from './ui/Skeleton'
import VariantComparison from './VariantComparison'
import { useMoney } from './useCosts'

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

function Versions({ project, data }: { project: Project; data: VariantOverview }) {
  const { t } = useTranslation()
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

  return (
    <section className="card">
      <h3>{t('variants.heading')}</h3>
      <p className="muted">{t('variants.intro')}</p>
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
          <table className="table">
            <thead>
              <tr>
                <th>{t('variants.name')}</th>
                <th>{t('variants.from')}</th>
                <th>{t('variants.progress')}</th>
                <th>{t('variants.words')}</th>
                <th>{t('variants.cost')}</th>
                <th>{t('variants.created')}</th>
                {data.original_title !== null && <th>{t('variants.compare.heading')}</th>}
              </tr>
            </thead>
            <tbody>
              {data.variants.map((v) => (
                <tr key={v.slug}>
                  <td>{name(v.slug, v.title)}</td>
                  <td>{t('chapters.label', { number: v.branch_from })}</td>
                  <td>{t('variants.approvedOf', { approved: v.approved, chapters: v.chapters })}</td>
                  <td>{fmt.number(v.words)}</td>
                  <td>{money(v.cost_usd)}</td>
                  <td>{fmt.date(v.branched_at, 'medium')}</td>
                  {data.original_title !== null && (
                    <td>
                      <Link
                        to={{ search: `?${new URLSearchParams({ compare: v.slug })}` }}
                        aria-label={t('variants.compare.withNamed', { title: v.title })}
                      >
                        {t('variants.compare.with')}
                      </Link>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small-text">{t('variants.costHint')}</p>
        </>
      )}
    </section>
  )
}

export default function VariantsTab({ project }: { project: Project }) {
  const { data, error } = useApiData(() => variantsApi.overview(project.slug), [project.slug])
  const compare = useSearchParams()[0].get('compare')
  if (!data) return error ? <ErrorMessage error={error} /> : <Skeleton />
  return (
    <>
      <Versions project={project} data={data} />
      {data.variants.some((v) => v.slug === compare) && <VariantComparison key={compare} variant={compare!} />}
      {!project.variant_of && <CreateForm key={project.slug} slug={project.slug} last={data.last_branch} />}
    </>
  )
}

export const tab: ProjectTab = {
  path: 'variants',
  labelKey: 'tabs.variants',
  descKey: 'tabDesc.variants',
  order: 55,
  group: 'write',
  icon: GitBranch,
  visible: (project) => !project.translation_of,
  render: ({ project }) => <VariantsTab project={project} />,
}
