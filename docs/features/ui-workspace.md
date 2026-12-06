# Chapter workspace and UI polish (M30)

## Goal
After the redesign (M23) BookForge looks consistent but still utilitarian, and some features are hard to find. The chapter view stacks about twelve sections (briefing, issues, plan, editor, five collapsible panels with their own settings, revise, proposals, versions, approval), up to six levels deep. Most AI actions have no short explanation of what they do. M30 makes the chapter view a focused workspace, explains every feature where it is used and flattens navigation, without making the UI busier.

## Direction (chosen by the owner from mockups)
- **Calm editorial look, existing colours kept.** The light, dark and system themes and every colour token from M23 stay unchanged (GitHub grey, navy slate, blue accent). New: serif (Georgia, `--font-serif`) for page, project and chapter titles; Inter stays for controls. More whitespace, hairline dividers instead of boxed cards, step indicators as dots.
- **Chapter view: editor plus tool rail.** The editor stays in the centre. Check, autopilot, craft, beta readers, style model, revise, proposals and versions open as tabs in a rail on the right, one at a time. A thin step bar on top shows Plan → Draft → Check → Approval.
- **Info tips everywhere.** The existing `InfoTip` (`components/ui/InfoTip.tsx`) goes next to every AI action and section heading; every tab and page gets a one-line description.

## Design
- **Tabs and pages** get an optional `descKey` (`projectTab.ts`, `page.ts`): shown under the active tab's title in `ProjectHero` and as a subtitle in the `Ctrl+K` palette.
- **Chapter panels** (`ChapterPanels.tsx`) get an optional `tipKey`, shown as an `InfoTip` in the `Collapsible` header and later in the rail tab.
- **Tip texts** live in each feature's `i18n/{de,en}/<feature>.json` under `tip` keys; no central help file.
- **Chapter workspace:** `ChapterView.tsx` keeps the state and wiring only; the layout moves to new files (`ChapterWorkspace`, `ChapterToolRail`, `ChapterSteps`) because of the 15 KB limit.
  - The open rail tab is in the URL (`?panel=<id>`), so links and the palette can open it.
  - `ChapterSteps` derives the step from `chapter.status` and carries the current step's main action (approve plan, write, check, approve).
  - Briefing, plan and clarifying questions fold into one plan card above the editor that collapses once the plan is approved.
  - Open issues show as a count badge on the Check rail tab instead of a block above the plan.
  - Settings inside a panel (autopilot) move from `<details>` into a small settings popover.
  - Below 1280 px the rail shrinks to icons; below 900 px it opens as a bottom sheet.
- **Navigation:** breadcrumbs (project › tab › chapter) in `ProjectHero`; tabs and panels may register palette actions (e.g. "Check chapter", "Start autopilot", "Export") through an optional `commands` field; settings and costs become labelled entries instead of small hero icons.

## Out of scope
- New colours or a new theme.
- An onboarding tour or a global help mode.
- Changes to the backend; M30 is frontend only.

## Slices
Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Spec | this file, ROADMAP row | – | claude/ui-workspace-0-spec |
| 1 | Visual polish | CSS only, colour values unchanged: serif titles, spacing, hairlines instead of boxed cards, button variants, focus ring, light and dark (~250 CSS lines, `release:patch`) | 0 | claude/ui-workspace-1-polish |
| 2 | Info tips everywhere | `descKey` for tabs and pages (description under the tab title), `tipKey` for chapter panels, `InfoTip` at every AI action, palette subtitles, de/en texts (~250 LoC plus i18n, `release:minor`) | 1 | claude/ui-workspace-2-tips |
| 3 | Chapter workspace | editor with right tool rail (one panel at a time, `?panel=`), step bar, compact plan card, issue badge, autopilot settings popover, responsive layout, README feature entry, `docs/guide/chapters.md` section linking this spec (and removing `ui-workspace.md` from `INTERNAL_SPECS` in `backend/tests/test_docs.py`), e2e updates (~700 LoC with review guide, `release:minor`) | 2 | claude/ui-workspace-3-chapter |
| 4 | Flatter navigation | breadcrumbs, palette actions, labelled settings and costs entries, guide updates, removes this Slices section, ROADMAP done (~250 LoC, `release:minor`) | 3 | claude/ui-workspace-4-nav |

Slice 3 stays one PR: rail, step bar and plan card only give a usable chapter view together.
