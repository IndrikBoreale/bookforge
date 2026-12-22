import { ApiError, request, json, p, type Body, type Model, del } from './api'
import type { CostEstimate } from './costsApi'

// Simulated beta readers (M21): reader personas, reading run and report. Types come from the generated OpenAPI schema.

export type Persona = Model<'Persona'>
export type PersonaCreate = Body<'PersonaCreate'>
export type PersonaUpdate = Body<'PersonaUpdate'>
export type Patience = Persona['patience']
export type Focus = Persona['focus'][number]

export const PATIENCE_VALUES = ['low', 'medium', 'high'] as const satisfies readonly Patience[]
export const FOCUS_VALUES = [
  'plot',
  'characters',
  'worldbuilding',
  'romance',
  'action',
] as const satisfies readonly Focus[]
export const MAX_PERSONAS = 5

export type RunRequest = Body<'RunRequest'>
export type BetaScope = NonNullable<RunRequest['scope']>
export type BetaModel = NonNullable<RunRequest['model']>
export type BetaJob = Model<'BetaJob'>
export type BetaReport = Model<'BetaReport'>
export type PersonaCurve = Model<'PersonaCurve'>
export type TopFinding = Model<'TopFinding'>
export type BetaChapter = Model<'BetaChapter'>
export type ChapterFinding = Model<'ChapterFinding'>
export type AddIssuesResult = Model<'AddIssuesResult'>

export const SCOPES = ['all', 'sample', 'changed'] as const satisfies readonly BetaScope[]
export const MODELS = ['sonnet', 'opus', 'haiku'] as const satisfies readonly BetaModel[]

const base = (slug: string) => `${p(slug)}/beta-readers`

export const betaReadersApi = {
  listPersonas: (slug: string) => request<Persona[]>(`${base(slug)}/personas`),
  createPersona: (slug: string, data: PersonaCreate) =>
    request<Persona>(`${base(slug)}/personas`, json('POST', data)),
  updatePersona: (slug: string, id: number, data: PersonaUpdate) =>
    request<Persona>(`${base(slug)}/personas/${id}`, json('PUT', data)),
  deletePersona: (slug: string, id: number) =>
    del(`${base(slug)}/personas/${id}`),
  suggestPersonas: (slug: string, count: number, replace: boolean) =>
    request<Persona[]>(`${base(slug)}/personas/suggest`, json('POST', { count, replace })),
  estimateRun: (slug: string, run: Required<RunRequest>) =>
    request<CostEstimate>(
      `${base(slug)}/estimate?${new URLSearchParams({ scope: run.scope, model: run.model, sample: String(run.sample) })}`,
    ),
  startRun: (slug: string, run: RunRequest) => request<BetaJob>(`${base(slug)}/run`, json('POST', run)),
  /** Job status; each call advances the run through its phases. */
  runStatus: (slug: string) => request<BetaJob | null>(`${base(slug)}/run`),
  /** The report of the latest run, null if there is none yet. */
  report: (slug: string) =>
    request<BetaReport>(`${base(slug)}/report`).catch((e: unknown) => {
      if (e instanceof ApiError && e.code === 'beta.no_report') return null
      throw e
    }),
  chapter: (slug: string, number: number) => request<BetaChapter>(`${base(slug)}/chapters/${number}`),
  /** Adds findings as open chapter issues for the auto-fix; without fingerprints all non-positive ones. */
  addIssues: (slug: string, number: number, fingerprints?: string[]) =>
    request<AddIssuesResult>(`${base(slug)}/chapters/${number}/issues`, json('POST', { fingerprints: fingerprints ?? null })),
}

export const isBetaRunning = (job?: BetaJob | null) => job?.status === 'in_progress'
