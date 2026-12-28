import { useRef, type KeyboardEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { LucideIcon } from 'lucide-react'
import type { ChapterCtx } from './chapterContext'
import type { ChapterPanel } from './chapterPanel'
import { useEntryName, type EntryNotes } from './useEntryName'

/** Icon (small windows), name and notes of an entry of the rail. */
export function RailEntry({ icon: Icon, title, count, unsaved, children }: EntryNotes & { icon: LucideIcon; title: string; children?: ReactNode }) {
  return (
    <>
      <Icon className="chapter-rail-icon" size={18} aria-hidden />
      <span className="chapter-rail-label">{title}</span>
      {children}
      {unsaved && <span className="chapter-rail-unsaved" aria-hidden />}
      {count > 0 && (
        <span className="badge chapter-rail-badge" aria-hidden>
          {count}
        </span>
      )}
    </>
  )
}

type Props = {
  ctx: ChapterCtx
  panels: ChapterPanel[]
  label: string
  id?: string
  hidden?: boolean
  /** Id of the open panel, also if it is in another list */
  open: string | null
  notes: (panel: ChapterPanel) => EntryNotes
  tabId: (id: string) => string
  panelId: (id: string) => string
  onOpen: (id: string | null) => void
}

/** One list of tools in the rail. Arrow keys move between its tabs, Enter or a click opens one, a second click closes it. */
export default function ChapterRailTabs({ ctx, panels, label, id, hidden, open, notes, tabId, panelId, onOpen }: Props) {
  const { t } = useTranslation()
  const name = useEntryName()
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])
  const openIndex = panels.findIndex((panel) => panel.id === open)

  function onTabKey(e: KeyboardEvent<HTMLButtonElement>, i: number) {
    const last = panels.length - 1
    const next =
      e.key === 'ArrowDown' || e.key === 'ArrowRight'
        ? i === last ? 0 : i + 1
        : e.key === 'ArrowUp' || e.key === 'ArrowLeft'
          ? i === 0 ? last : i - 1
          : e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? last
              : null
    if (next === null) return
    e.preventDefault()
    tabRefs.current[next]?.focus()
  }

  return (
    <div role="tablist" id={id} aria-orientation="vertical" aria-label={label} className="chapter-rail-list" hidden={hidden}>
      {panels.map((panel, i) => {
        const title = t(panel.titleKey(ctx))
        const selected = panel.id === open
        return (
          <button
            key={panel.id}
            ref={(el) => {
              tabRefs.current[i] = el
            }}
            type="button"
            role="tab"
            id={tabId(panel.id)}
            aria-controls={panelId(panel.id)}
            aria-selected={selected}
            aria-label={name(title, notes(panel))}
            title={title}
            tabIndex={i === Math.max(openIndex, 0) ? 0 : -1}
            disabled={ctx.streaming}
            className="chapter-rail-tab"
            onClick={() => onOpen(selected ? null : panel.id)}
            onKeyDown={(e) => onTabKey(e, i)}
          >
            <RailEntry icon={panel.icon} title={title} {...notes(panel)} />
          </button>
        )
      })}
    </div>
  )
}
