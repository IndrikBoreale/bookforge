import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useMatch, useNavigate } from 'react-router-dom'
import { BookOpen, FileText, type LucideIcon } from 'lucide-react'
import { chaptersApi } from '../chaptersApi'
import { NAV, onOpenPalette } from '../nav'
import { PANELS } from './ChapterPanels'
import { projectLabel } from '../projectLabel'
import { projectsApi } from '../projectsApi'
import { TABS } from '../projectTabs'
import { useApiData } from '../useApi'

interface Item {
  key: string
  label: string
  /** One-line description under the label (tabs and pages) */
  desc?: string
  kind: string
  icon: LucideIcon
  to: string
}

const LIMIT = 50

/** Fuzzy match: every query character in order; lower scores are better, null is no match. */
function fuzzyScore(query: string, text: string): number | null {
  const q = query.toLowerCase().replace(/\s+/g, '')
  const s = text.toLowerCase()
  let score = 0
  let pos = -1
  for (const ch of q) {
    const next = s.indexOf(ch, pos + 1)
    if (next < 0) return null
    score += pos < 0 ? next : next - pos - 1
    pos = next
  }
  return score
}

/**
 * Ctrl+K / Cmd+K palette: actions of the open project and chapter (`commands` of tabs and chapter
 * panels), then jump to pages, projects, tabs and chapters of the open project.
 */
export default function CommandPalette() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const slug = useMatch('/projects/:slug/*')?.params.slug
  const chapterNumber = Number(useMatch('/projects/:slug/chapters/:number')?.params.number) || null
  const dialogRef = useRef<HTMLDialogElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  // Loaded only while the palette is open; errors just leave those entries out.
  const projects = useApiData(() => (open ? projectsApi.listProjects() : Promise.resolve([])), [open]).data ?? []
  const chapters =
    useApiData(() => (open && slug ? chaptersApi.listChapters(slug) : Promise.resolve([])), [open, slug]).data ?? []

  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    const off = onOpenPalette(() => setOpen(true))
    return () => {
      window.removeEventListener('keydown', onKey)
      off()
    }
  }, [])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      setQuery('')
      setActive(0)
      dialog.showModal()
    } else if (!open && dialog.open) dialog.close()
  }, [open])

  const project = projects.find((p) => p.slug === slug)
  const base = slug ? `/projects/${encodeURIComponent(slug)}` : ''
  const chapter = chapters.find((c) => c.number === chapterNumber)
  const action = t('palette.action')
  const all: Item[] = [
    ...(project && chapter
      ? PANELS.flatMap((panel) =>
          (panel.commands ?? [])
            .filter((cmd) => cmd.when?.(project, chapter) ?? true)
            .map((cmd) => ({
              key: `action:panel:${panel.id}:${cmd.id}`,
              label: t(cmd.labelKey),
              desc: cmd.descKey && t(cmd.descKey),
              kind: action,
              icon: cmd.icon ?? panel.icon,
              to: `${base}/chapters/${chapter.number}?panel=${panel.id}`,
            })),
        )
      : []),
    ...(project
      ? TABS.filter((tab) => tab.visible?.(project) ?? true).flatMap((tab) =>
          (tab.commands ?? [])
            .filter((cmd) => cmd.when?.(project) ?? true)
            .map((cmd) => {
              const desc = cmd.descKey ?? tab.descKey
              return {
                key: `action:tab:${tab.path}:${cmd.id}`,
                label: t(cmd.labelKey),
                desc: desc && t(desc),
                kind: action,
                icon: cmd.icon ?? tab.icon,
                to: `${base}/${cmd.target ?? tab.path}`,
              }
            }),
        )
      : []),
    ...(project
      ? TABS.filter((tab) => tab.visible?.(project) ?? true).map((tab) => ({
          key: `tab:${tab.path}`,
          label: t(tab.labelKey),
          desc: tab.descKey && t(tab.descKey),
          kind: project.title,
          icon: tab.icon,
          to: `${base}/${tab.path}`,
        }))
      : []),
    ...chapters.map((c) => ({
      key: `chapter:${c.number}`,
      label: `${t('chapters.label', { number: c.number })}${c.title ? `: ${c.title}` : ''}`,
      kind: t('palette.chapter'),
      icon: FileText,
      to: `${base}/chapters/${c.number}`,
    })),
    ...projects.map((p) => ({
      key: `project:${p.slug}`,
      label: projectLabel(p),
      kind: t('palette.project'),
      icon: BookOpen,
      to: `/projects/${encodeURIComponent(p.slug)}`,
    })),
    ...NAV.map((n) => ({
      key: `page:${n.to}`,
      label: t(n.labelKey),
      desc: n.descKey && t(n.descKey),
      kind: t('palette.page'),
      icon: n.icon,
      to: n.to,
    })),
  ]
  const items = query.trim()
    ? all
        .map((item) => ({ item, score: fuzzyScore(query, item.label) }))
        .filter((m): m is { item: Item; score: number } => m.score !== null)
        .sort((a, b) => a.score - b.score)
        .map((m) => m.item)
        .slice(0, LIMIT)
    : all.slice(0, LIMIT)
  const current = Math.min(active, Math.max(items.length - 1, 0))

  function go(item: Item | undefined) {
    if (!item) return
    setOpen(false)
    navigate(item.to)
  }

  function move(delta: number) {
    if (items.length === 0) return
    const next = (current + delta + items.length) % items.length
    setActive(next)
    listRef.current?.children[next]?.scrollIntoView({ block: 'nearest' })
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'ArrowDown') move(1)
    else if (e.key === 'ArrowUp') move(-1)
    else if (e.key === 'Enter') go(items[current])
    // Focus trap: the input is the only focus target; the list is driven by the arrow keys.
    else if (e.key !== 'Tab') return
    e.preventDefault()
  }

  return (
    <dialog
      ref={dialogRef}
      className="palette"
      aria-label={t('palette.open')}
      onClose={() => setOpen(false)}
      onClick={(e) => e.target === dialogRef.current && setOpen(false)}
    >
      {open && (
        <>
          <input
            autoFocus
            role="combobox"
            aria-expanded
            aria-controls="palette-list"
            aria-activedescendant={items[current] ? `palette-${current}` : undefined}
            placeholder={t('palette.placeholder')}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setActive(0)
            }}
            onKeyDown={onKeyDown}
          />
          <ul id="palette-list" role="listbox" ref={listRef}>
            {items.length === 0 && <li className="empty">{t('palette.noResults')}</li>}
            {items.map((item, i) => (
              <li
                key={item.key}
                id={`palette-${i}`}
                role="option"
                aria-selected={i === current}
                onMouseMove={() => setActive(i)}
                onClick={() => go(item)}
              >
                <item.icon size={16} />
                <span className="palette-text">
                  <span className="ellipsis">{item.label}</span>
                  {item.desc && <span className="palette-desc ellipsis">{item.desc}</span>}
                </span>
                <span className="kind">{item.kind}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </dialog>
  )
}
