import { useId, useRef, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { X } from 'lucide-react'
import { panelsFor } from './ChapterPanels'
import { ChapterContext, type ChapterCtx } from './chapterContext'
import InfoTip from './ui/InfoTip'

type Props = {
  ctx: ChapterCtx
  /** Panel id from the URL (`?panel=`); ignored when that panel does not apply to the chapter */
  requested: string | null
  onOpen: (id: string | null) => void
}

/**
 * The chapter's tools as a tab list on the right; one panel is open at a time. Arrow keys move
 * between tabs, Enter or a click opens one (a second click closes it), Esc closes the open panel.
 * Every panel stays mounted while closed, so running tools (autopilot) keep their state; while a
 * text streams into the editor they are hidden and the tabs disabled; once Claude
 * writes for sure, those that depend on the text are removed and start anew with it (all but `keep`).
 */
export default function ChapterToolRail({ ctx, requested, onOpen }: Props) {
  const { t } = useTranslation()
  const base = useId()
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([])
  const panels = panelsFor(ctx)
  const openIndex = panels.findIndex((p) => p.id === requested)
  const open = openIndex >= 0 ? requested : null
  const tabId = (id: string) => `${base}-tab-${id}`
  const panelId = (id: string) => `${base}-panel-${id}`

  const close = () => {
    const tab = tabRefs.current[openIndex]
    onOpen(null)
    tab?.focus()
  }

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

  if (panels.length === 0) return null
  return (
    <aside
      className={`chapter-rail${openIndex >= 0 && !ctx.streaming ? ' has-panel' : ''}`}
      onKeyDown={(e) => {
        // Esc inside a panel's own popup (info tip, settings) closes that first
        if (e.key === 'Escape' && openIndex >= 0 && !e.defaultPrevented) close()
      }}
    >
      {(!ctx.writing || panels.some((panel) => panel.keep)) && (
        <ChapterContext value={ctx}>
          <div className="chapter-rail-panels" hidden={openIndex < 0 || ctx.streaming}>
            {panels.filter((panel) => panel.keep || !ctx.writing).map((panel) => {
              const title = t(panel.titleKey(ctx))
              const tip = panel.tipKey?.(ctx)
              return (
                <section key={panel.id} id={panelId(panel.id)} role="tabpanel" aria-labelledby={tabId(panel.id)} hidden={panel.id !== open}>
                  <header className="chapter-rail-head">
                    <h3>{title}</h3>
                    {tip && <InfoTip text={t(tip)} />}
                    <button type="button" className="small secondary icon-button" aria-label={t('workspace.rail.close')} title={t('workspace.rail.close')} onClick={close}>
                      <X size={15} aria-hidden />
                    </button>
                  </header>
                  <div className="stack chapter-rail-body">{panel.render(ctx)}</div>
                </section>
              )
            })}
          </div>
        </ChapterContext>
      )}
      <div role="tablist" aria-orientation="vertical" aria-label={t('workspace.rail.label')} className="chapter-rail-tabs">
        {panels.map((panel, i) => {
          const Icon = panel.icon
          const title = t(panel.titleKey(ctx))
          const count = panel.badge?.(ctx) ?? 0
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
              aria-label={count ? `${title} (${t('workspace.rail.badge', { count })})` : title}
              title={title}
              tabIndex={i === Math.max(openIndex, 0) ? 0 : -1}
              disabled={ctx.streaming}
              className="chapter-rail-tab"
              onClick={() => onOpen(selected ? null : panel.id)}
              onKeyDown={(e) => onTabKey(e, i)}
            >
              <Icon size={18} aria-hidden />
              <span className="chapter-rail-label">{title}</span>
              {count > 0 && (
                <span className="badge chapter-rail-badge" aria-hidden>
                  {count}
                </span>
              )}
            </button>
          )
        })}
      </div>
    </aside>
  )
}
