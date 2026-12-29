import type { Project } from './api'
import { chaptersApi, type Chapter } from './chaptersApi'
import { useApiData } from './useApi'

export interface BookStats {
  chapters: Chapter[]
  words: number
  approved: number
  issues: number
}

interface Loaded {
  stats: Record<string, BookStats>
  /** Projects whose numbers could not be loaded; the others are shown all the same. */
  failed: { project: Project; error: unknown }[]
}

/** Chapters and open issues of every project. */
async function loadStats(projects: Project[]): Promise<Loaded> {
  const loaded: Loaded = { stats: {}, failed: [] }
  await Promise.all(
    projects.map(async (project) => {
      try {
        const [chapters, issues] = await Promise.all([
          chaptersApi.listChapters(project.slug),
          chaptersApi.listIssues(project.slug, 'open'),
        ])
        const words = chapters.reduce((sum, c) => sum + c.word_count, 0)
        const approved = chapters.filter((c) => c.status === 'approved').length
        loaded.stats[project.slug] = { chapters, words, approved, issues: issues.length }
      } catch (error) {
        loaded.failed.push({ project, error })
      }
    }),
  )
  return loaded
}

/** The numbers of all books for the home page. */
export function useBookStats(projects: Project[] | null) {
  const { data: loaded, loading, reload } = useApiData(() => loadStats(projects ?? []), [projects])
  const all = projects ?? []
  const failed = (loaded?.failed ?? []).filter((f) => all.some((p) => p.slug === f.project.slug))
  const isFailed = (p: Project) => failed.some((f) => f.project.slug === p.slug)
  // Totals only once every project has answered and at least one has numbers: until then no zeros
  const answered = all.every((p) => loaded?.stats[p.slug] || isFailed(p))
  const stats = loaded && answered && failed.length < all.length ? loaded.stats : null
  return { stats, of: (p: Project) => loaded?.stats[p.slug], failed, isFailed, loading, reload }
}
