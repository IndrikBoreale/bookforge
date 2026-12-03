import type { Project } from './api'

// Cover placeholder for projects without a cover image (project hero, sidebar).
const GENRE_COLOURS: Record<string, string> = { fantasy: 'var(--chart-4)', scifi: 'var(--chart-1)' }

/** Cover placeholder background, derived from the main genre. */
export function coverColor(project: Project) {
  const base = GENRE_COLOURS[project.genre ?? ''] ?? 'var(--chart-2)'
  return `linear-gradient(135deg, ${base}, color-mix(in srgb, ${base} 55%, var(--side)))`
}

export function initials(title: string) {
  const words = title.trim().split(/\s+/).filter(Boolean)
  return words
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('')
}
