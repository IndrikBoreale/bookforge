import { Glasses, Users } from 'lucide-react'
import EmptyState from './ui/EmptyState'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { betaReadersApi, MAX_PERSONAS, type Persona, type PersonaCreate } from '../betaReadersApi'
import type { ProjectTab } from '../projectTab'
import { useAction, useApiData } from '../useApi'
import { ask, useLoss } from '../useLoss'
import BetaPersonaCard, { PERSONAS } from './BetaPersonaCard'
import BetaPersonaForm from './BetaPersonaForm'
import BetaReportView from './BetaReportView'
import BetaRunPanel from './BetaRunPanel'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'
import '../styles/betaReaders.css'

const DEFAULT_SUGGESTIONS = 3

/** Simulated beta readers (M21): reader personas, reading run, engagement curve and report. */
export default function BetaReadersTab({ project }: { project: Project }) {
  const { t } = useTranslation()
  const slug = project.slug
  const { data, setData, error: loadError } = useApiData(() => betaReadersApi.listPersonas(slug), [slug])
  const [adding, setAdding] = useState(false)
  const { run, attempt, busy, busyKey, error } = useAction<'suggest' | 'more' | 'create'>()
  const loss = useLoss()
  const report = useApiData(() => betaReadersApi.report(slug), [slug])

  if (!data) return loadError ? <ErrorMessage error={loadError} /> : <Skeleton />
  const personas = data
  // New ones replace all: nothing typed into one meanwhile could stay
  const replacing = busyKey === 'suggest'
  const full = personas.length >= MAX_PERSONAS

  async function suggest() {
    if (!ask(personas.length > 0 ? t('betaReaders.confirmReplace') : '', loss('replacesPersona', PERSONAS))) return
    const result = await run(() => betaReadersApi.suggestPersonas(slug, DEFAULT_SUGGESTIONS, true), 'suggest')
    if (result) setData(result)
  }

  async function suggestOne() {
    const result = await run(() => betaReadersApi.suggestPersonas(slug, 1, false), 'more')
    if (result) setData(result)
  }

  async function create(body: PersonaCreate) {
    const created = await attempt(() => betaReadersApi.createPersona(slug, body), 'create')
    setData((all) => [...(all ?? []), created])
    setAdding(false)
  }

  // From the latest list: "save and leave" stores several personas before the first one is rendered
  const replace = (p: Persona) => setData((all) => all && all.map((x) => (x.id === p.id ? p : x)))
  const remove = (id: number) => setData((all) => all && all.filter((x) => x.id !== id))

  return (
    <section className="card">
      <h2>{t('betaReaders.heading')}</h2>
      <p className="muted">{t('betaReaders.intro')}</p>
      <p className="hint">{t('betaReaders.hypothesis')}</p>

      <h3>{t('betaReaders.personas')}</h3>
      {personas.length === 0 && <EmptyState icon={Users} title={t('betaReaders.empty')} />}
      <ul className="beta-personas" inert={replacing}>
        {personas.map((p) => (
          <BetaPersonaCard key={p.id} slug={slug} persona={p} locked={replacing} onChanged={replace} onDeleted={remove} />
        ))}
      </ul>

      {adding ? (
        <BetaPersonaForm onSave={create} onCancel={() => setAdding(false)} />
      ) : (
        <div className="row">
          <button type="button" disabled={busy} onClick={() => void suggest()}>
            {replacing
              ? t('betaReaders.suggesting')
              : personas.length > 0
                ? t('betaReaders.suggestNew')
                : t('betaReaders.suggest')}
          </button>
          {personas.length > 0 && (
            <button type="button" className="secondary" disabled={busy || full} onClick={() => void suggestOne()}>
              {busyKey === 'more' ? t('betaReaders.suggesting') : t('betaReaders.suggestOne')}
            </button>
          )}
          <button type="button" className="secondary" disabled={busy || full} onClick={() => setAdding(true)}>
            {t('betaReaders.add')}
          </button>
          {full && <span className="muted">{t('betaReaders.full', { max: MAX_PERSONAS })}</span>}
        </div>
      )}
      <ErrorMessage error={error} />

      <BetaRunPanel slug={slug} readers={personas.filter((p) => p.active).length} onFinished={report.reload} />
      <ErrorMessage error={report.error} />
      {report.data && <BetaReportView report={report.data} />}
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'beta-readers',
  labelKey: 'tabs.betaReaders',
  descKey: 'tabDesc.betaReaders',
  order: 75,
  group: 'review',
  icon: Glasses,
  render: ({ project }) => <BetaReadersTab project={project} />,
}
