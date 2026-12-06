import { request, json, p, type Model, post } from './api'

// Autopilot with a quality gate per chapter (M19).
// Types come from the generated OpenAPI schema (see api.ts).

export type AutopilotSettings = Model<'AutopilotSettings'>
export type AutopilotRun = Model<'AutopilotRun'>
export type AutopilotState = Model<'AutopilotState'>
export type AutopilotEstimate = Model<'AutopilotEstimate'>
export type AutopilotRound = Model<'Round'>
export type AutopilotFinding = Model<'AutopilotFinding'>

export const autopilotApi = {
  getAutopilotSettings: (slug: string) => request<AutopilotSettings>(`${p(slug)}/autopilot/settings`),
  saveAutopilotSettings: (slug: string, data: AutopilotSettings) =>
    request<AutopilotSettings>(`${p(slug)}/autopilot/settings`, json('PUT', data)),
  getAutopilot: (slug: string, n: number) => request<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot`),
  estimateAutopilot: (slug: string, n: number) =>
    request<AutopilotEstimate>(`${p(slug)}/chapters/${n}/autopilot/estimate`),
  startAutopilot: (slug: string, n: number) =>
    post<AutopilotRun>(`${p(slug)}/chapters/${n}/autopilot`),
  cancelAutopilot: (slug: string, n: number) =>
    post<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot/cancel`),
}

export const isAutopilotRunning = (run?: AutopilotRun | null) => run?.status === 'running'
