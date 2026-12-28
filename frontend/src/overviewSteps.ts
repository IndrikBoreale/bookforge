import type { Project } from './api'
import type { NextStep, StepCode } from './overviewApi'
import type { Area } from './projectTab'

/** Where the button of a step leads, below `/projects/:slug/`, and the area it belongs to. The whole
 * address: `stepUrl`. */
export const STEPS: Record<StepCode, { area: Area; to: (step: NextStep, project: Project) => string }> = {
  finished: { area: 'publish', to: () => 'export' },
  writing: { area: 'write', to: ({ chapter }) => `chapters/${chapter}` },
  upload_script: { area: 'plan', to: () => 'script' },
  analyze_script: { area: 'plan', to: () => 'script' },
  resolve_script: { area: 'plan', to: () => 'script' },
  chapter_plan: { area: 'write', to: ({ chapter }) => `chapters/${chapter}` },
  chapter_draft: { area: 'write', to: ({ chapter }) => `chapters/${chapter}` },
  chapter_check: { area: 'write', to: ({ chapter }) => `chapters/${chapter}` },
  chapter_approval: { area: 'write', to: ({ chapter }) => `chapters/${chapter}` },
  create_outline: { area: 'plan', to: () => 'outline' },
  add_script: { area: 'plan', to: () => 'script' },
  fill_bible: { area: 'plan', to: () => 'bible' },
  fill_timeline: { area: 'plan', to: () => 'timeline' },
  plan_chapters: { area: 'write', to: () => 'chapters' },
  adopt_variant: { area: 'write', to: (_, { slug }) => `variants?${new URLSearchParams({ compare: slug })}` },
  review_book: { area: 'check', to: () => 'book' },
  review_running: { area: 'check', to: () => 'book' },
  fix_findings: { area: 'check', to: () => 'book#fixes' },
  translate: { area: 'write', to: () => 'translation' },
  translation_running: { area: 'write', to: () => 'translation' },
  translation_failed: { area: 'write', to: () => 'translation' },
  // The backups are there
  unreadable: { area: 'plan', to: () => 'settings' },
  // Its own settings name the backup folder, if those of the original do not open
  original_unreadable: { area: 'plan', to: ({ original }) => (original?.opens === false ? 'settings#auto-backup' : 'settings') },
  export: { area: 'publish', to: () => 'export' },
}

/** The address behind the button. A step can lead to the original instead of the book itself. */
export function stepUrl(step: NextStep, project: Project): string {
  const slug = step.original?.opens ? step.original.slug : project.slug
  return `/projects/${encodeURIComponent(slug)}/${STEPS[step.code].to(step, project)}`
}
