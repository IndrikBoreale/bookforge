import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown, Ellipsis, X } from 'lucide-react'
import { useRememberedOpen } from '../useRememberedOpen'
import { panelsFor, type ChapterPanel } from './ChapterPanels'
import ChapterRailTabs, { RailEntry } from './ChapterRailTabs'
import { ChapterContext, type ChapterCtx } from './chapterContext'
import InfoTip from './ui/InfoTip'
import InputScope from './ui/InputScope'
import { useEntryName } from './useEntryName'
import { PLAN, PLAN_ENTRY, type ScenePlan } from './useScenePlan'

type Props = {
  ctx: ChapterCtx
  plan: ScenePlan
  /** Panel id from the URL (`?panel=`); ignored when that panel does not apply to the chapter */
  requested: string | null
  onOpen: (id: string | null) => void
}

/**
 * The chapter's tools as a list on the right: the scene plan, which opens above the text beside any
 * tool, the tools used all the time, and the others under "More tools". One tool is open at a time;
 * Esc closes it. That list opens by itself for a tool in it that a link asks for, that runs or that
 * has more waiting than before.
 * Every panel stays mounted while closed, so running tools (autopilot) keep their state; while a
 * text streams into the editor they are hidden and the tabs disabled; once Claude
 * writes for sure, those that depend on the text are removed and start anew with it (all but `keep`).
 */
export default function ChapterToolRail({ ctx, plan, requested, onOpen }: Props) {
  const { t } = useTranslation()
  const base = useId()
  const name = useEntryName()
  // Panels that hold unsaved input
  const [unsaved, setUnsaved] = useState<Record<string, boolean>>({})
  const all = panelsFor(ctx)
  const above = all.find((panel) => panel.place === 'above')
  const panels = all.filter((panel) => panel.place !== 'above')
  const main = panels.filter((panel) => !panel.place)
  const more = panels.filter((panel) => panel.place === 'more')
  const open = panels.find((panel) => panel.id === requested)?.id ?? null
  const openInMore = more.some((panel) => panel.id === open)
  const tabId = (id: string) => `${base}-tab-${id}`
  const panelId = (id: string) => `${base}-panel-${id}`

  const notes = (panel: ChapterPanel) => ({
    count: panel.badge?.(ctx) ?? 0,
    unsaved: panel.id !== open && (!!unsaved[panel.id] || !!panel.unsaved?.(ctx)),
  })
  const waiting = more.reduce((sum, panel) => sum + notes(panel).count, 0)
  const [moreOpen, toggleMore] = useRememberedOpen('more-tools', [openInMore && open, ctx.autopilotRunning, waiting])
  const moreNotes = moreOpen ? { count: 0, unsaved: false } : { count: waiting, unsaved: more.some((panel) => notes(panel).unsaved) }
  const planNotes = { count: plan.questions, unsaved: !plan.open && plan.unsaved }

  const close = () => {
    // The tab of a tool in the closed list is not there to take the focus
    const back = open && document.getElementById(openInMore && !moreOpen ? `${base}-more-entry` : tabId(open))
    onOpen(null)
    if (back) back.focus()
  }

  if (all.length === 0) return null
  const lists = { ctx, open, notes, tabId, panelId, onOpen }
  return (
    <aside
      className={`chapter-rail${open && !ctx.streaming ? ' has-panel' : ''}`}
      aria-label={t('workspace.rail.label')}
      onKeyDown={(e) => {
        // Esc inside a panel's own popup (info tip, settings) closes that first
        if (e.key === 'Escape' && open && !e.defaultPrevented) close()
      }}
    >
      {(!ctx.writing || panels.some((panel) => panel.keep)) && (
        <ChapterContext value={ctx}>
          <div className="chapter-rail-panels" hidden={!open || ctx.streaming}>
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
                  <div className="stack chapter-rail-body">
                    <InputScope onChange={(dirty) => setUnsaved((now) => ({ ...now, [panel.id]: dirty }))}>{panel.render?.(ctx)}</InputScope>
                  </div>
                </section>
              )
            })}
          </div>
        </ChapterContext>
      )}
      <div className="chapter-rail-tabs">
        {above && (
          <button
            type="button"
            id={PLAN_ENTRY}
            aria-expanded={plan.open}
            aria-controls={PLAN}
            aria-label={name(t(above.titleKey(ctx)), planNotes)}
            title={t(above.titleKey(ctx))}
            className="chapter-rail-tab"
            onClick={() => plan.toggle(!plan.open)}
          >
            <RailEntry icon={above.icon} title={t(above.titleKey(ctx))} {...planNotes} />
          </button>
        )}
        {main.length > 0 && <ChapterRailTabs {...lists} panels={main} label={t('workspace.rail.label')} />}
        {more.length > 0 && (
          <>
            <button
              type="button"
              id={`${base}-more-entry`}
              aria-expanded={moreOpen}
              aria-controls={`${base}-more`}
              aria-label={name(t('workspace.rail.more'), moreNotes)}
              title={t('workspace.rail.more')}
              className={`chapter-rail-tab chapter-rail-more${openInMore && !moreOpen ? ' active' : ''}`}
              onClick={() => toggleMore(!moreOpen)}
            >
              <RailEntry icon={Ellipsis} title={t('workspace.rail.more')} {...moreNotes}>
                <ChevronDown className="chapter-rail-chevron" size={14} aria-hidden />
              </RailEntry>
            </button>
            <ChapterRailTabs {...lists} panels={more} id={`${base}-more`} label={t('workspace.rail.more')} hidden={!moreOpen} />
          </>
        )}
      </div>
    </aside>
  )
}
