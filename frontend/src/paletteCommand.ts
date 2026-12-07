import type { LucideIcon } from 'lucide-react'
import type { Project } from './api'
import type { Chapter } from './chaptersApi'

/**
 * An action a project tab (`ProjectTab.commands`) or chapter panel (`ChapterPanel.commands`)
 * lists in the Ctrl+K palette's "Actions" group while its project or chapter is open.
 */
export interface PaletteCommand {
  /** Unique within its tab or panel. */
  id: string
  /** i18n key of the label, phrased as an action ("Export book"). */
  labelKey: string
  /** i18n key of the subtitle; defaults to the tab's `descKey`. */
  descKey?: string
  /** Defaults to the tab's or panel's icon. */
  icon?: LucideIcon
  /**
   * Tab commands: path below `/projects/:slug/`, optionally with `#<anchor>` (see `useAnchor`);
   * defaults to the tab's path. Panel commands always open their panel (`?panel=<id>`).
   */
  target?: string
  /** Shown only when this holds; `chapter` is set for chapter panel commands. */
  when?: (project: Project, chapter?: Chapter) => boolean
}
