import { request, json, p, type Model } from './api'

// Autopilot with a quality gate per chapter (M19).
// Types come from the generated OpenAPI schema (see api.ts).

export type AutopilotSettings = Model<'AutopilotSettings'>
export type AutopilotRun = Model<'AutopilotRun'>
export type AutopilotState = Model<'AutopilotState'>
export type AutopilotEstimate = Model<'AutopilotEstimate'>
export type AutopilotRound = Model<'Round'>
export type AutopilotGate = Model<'GateResult'>
export type AutopilotFinding = Model<'AutopilotFinding'>
export type AutopilotChange = Model<'PassageChange'>

export const autopilotApi = {
  getAutopilotSettings: (slug: string) => request<AutopilotSettings>(`${p(slug)}/autopilot/settings`),
  saveAutopilotSettings: (slug: string, data: AutopilotSettings) =>
    request<AutopilotSettings>(`${p(slug)}/autopilot/settings`, json('PUT', data)),
  getAutopilot: (slug: string, n: number) => request<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot`),
  estimateAutopilot: (slug: string, n: number) =>
    request<AutopilotEstimate>(`${p(slug)}/chapters/${n}/autopilot/estimate`),
  startAutopilot: (slug: string, n: number) =>
    request<AutopilotRun>(`${p(slug)}/chapters/${n}/autopilot`, { method: 'POST' }),
  cancelAutopilot: (slug: string, n: number) =>
    request<AutopilotState>(`${p(slug)}/chapters/${n}/autopilot/cancel`, { method: 'POST' }),
}
