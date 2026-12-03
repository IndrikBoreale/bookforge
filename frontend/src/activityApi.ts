import { request, p, type Model } from './api'

// Activity feed: the newest notable events of one project or of all projects.

export type ActivityEvent = Model<'ActivityEvent'>
export type ActivityKind = ActivityEvent['kind']

export const activityApi = {
  all: (limit = 12) => request<ActivityEvent[]>(`/api/activity?limit=${limit}`),
  project: (slug: string, limit = 12) => request<ActivityEvent[]>(`${p(slug)}/activity?limit=${limit}`),
}
