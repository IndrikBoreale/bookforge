import { request, p, type Model } from './api'

// Overview of a book (M33): next step, what waits for the author, chapters.
// Types come from the generated OpenAPI schema (see api.ts).

export type Overview = Model<'Overview'>
export type NextStep = Overview['step']
export type StepCode = NextStep['code']
export type WaitingKind = Overview['waiting'][number]['kind']

export const overviewApi = {
  get: (slug: string) => request<Overview>(`${p(slug)}/overview`),
}
