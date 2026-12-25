# Chapter workspace and UI polish (M30)

## Goal
After the redesign (M23) BookForge looks consistent but still utilitarian, and some features are hard to find. The chapter view stacks about twelve sections (briefing, issues, plan, editor, five collapsible panels with their own settings, revise, proposals, versions, approval), up to six levels deep. Most AI actions have no short explanation of what they do. M30 makes the chapter view a focused workspace, explains every feature where it is used and flattens navigation, without making the UI busier.

## Direction (chosen by the owner from mockups)
- **Calm editorial look, existing colours kept.** The light, dark and system themes and every colour token from M23 stay unchanged (GitHub grey, navy slate, blue accent). New: serif (Georgia, `--font-serif`) for page, project and chapter titles; Inter stays for controls. More whitespace, hairline dividers instead of boxed cards, step indicators as dots.
- **Chapter view: editor plus tool rail.** The editor stays in the centre. Check, autopilot, craft, beta readers, style model, revise, proposals and versions open as tabs in a rail on the right, one at a time. A thin step bar on top shows Plan → Draft → Check → Approval.
- **Info tips everywhere.** The existing `InfoTip` (`components/ui/InfoTip.tsx`) goes next to every AI action and section heading; every tab and page gets a one-line description.

## Design
- **Tabs and pages** get an optional `descKey` (`projectTab.ts`, `page.ts`): shown under the active tab's title in `ProjectHero` and as a subtitle in the `Ctrl+K` palette.
- **Chapter panels** (`chapterPanels/<id>.tsx`, collected by `ChapterPanels.tsx`) get an optional `tipKey`, shown as an `InfoTip` in the `Collapsible` header and later in the rail tab.
- **Tip texts** live in each feature's `i18n/{de,en}/<feature>.json` under `tip` keys; no central help file.
- **Chapter workspace:** `ChapterView.tsx` keeps the state and wiring only; the layout moves to new files (`ChapterWorkspace`, `ChapterToolRail`, `ChapterSteps`) because of the 15 KB limit.
  - The open rail tab is in the URL (`?panel=<id>`), so links and the palette can open it.
  - `ChapterSteps` derives the step from `chapter.status` and carries the current step's main action (approve plan, write, check, approve).
  - Briefing, plan and clarifying questions fold into one plan card above the editor that collapses once the plan is approved.
  - Open issues show as a count badge on the Check rail tab instead of a block above the plan.
  - Settings inside a panel (autopilot) move from `<details>` into a small settings popover.
  - Below 1280 px the rail shrinks to icons; below 900 px it opens as a bottom sheet.
- **Navigation:** breadcrumbs (series › project › tab › chapter, `ProjectCrumbs`) above the project hero; tabs and chapter panels may register palette actions (`PaletteCommand` in `paletteCommand.ts`: label, subtitle, icon, target, `when`) through an optional `commands` field, listed first in the `Ctrl+K` palette as "Actions". Panel actions open their rail panel (`?panel=<id>`); tab actions may target an anchor (`book#export`), which `useAnchor` scrolls to and focuses. Settings and costs are labelled buttons next to "continue writing" instead of small hero icons (not in the tab bar, which already scrolls at 1440 px).

## Unsaved input in forms
- A form with a "save" button registers with `useUnsavedInput({ dirty, busy, onSave, onDiscard, form })` (`useUnsavedInput.ts`). The one guard of the app (`components/ui/UnsavedInputGuard.tsx`, around the app in `App.tsx`) then asks before the page is left, reloaded or closed; the question is the one of the chapter view ([chapters.md](chapters.md)). One guard, because the router knows only one question at a time; so a page that renders its own `LeaveGuard` (the chapter view) registers no forms.
- "Save and leave" saves all forms with input, one after another in the order of the page. A form the browser finds invalid (`form`) is not sent; the dialog names the field. What fails does not keep the others from being saved: the author stays with the rest of the input and sees the first error. "Stay" while it saves ends it after the running request.
- `useEdits(saved, comparable)` (`useEdits.ts`) keeps only what the author changed and compares it with the saved values: no question once the text is back to what it was. Input typed while the form is being saved stays and counts as unsaved. The outline is locked meanwhile, because a save or a new outline renumbers its entries.
- Lists edited inline (`useCrudList` with `EditableList`) register their open edit form and the add form on their own. An edit sends only the changed fields, so a thread saved after the outline keeps the chapter numbers that were moved along.
- A form that is open only while something is edited and closes once it is saved uses `useEditForm(saved, save, comparable)` (`useEditForm.ts`): edits, save and question in one. It takes no input while it is being saved (`inert`), because that would go with the form. So do a form that Claude fills (voice profile, pronunciations) and proposals that are being replaced, until the answer is there.
- Before Claude replaces proposals (threads and setups by deriving or a new outline, relationships by a suggestion), the question says so if one of them is being edited with unsaved input (`editsProposal` in `useCrudList.ts`; #465). Nothing is asked about what surely stays: confirmed entries and threads found in the text of a chapter. While they are being replaced, the lists take no input and nothing of them can be saved.
- Covered: outline, plot threads, setups, length limits; KDP texts, cover briefing, A+ content; style; settings, context budget and backup settings; relationships, chapter times and changes, script events; Story Bible entries, voice profiles, series Bible, its descriptions for one volume; series description and volume summaries; reader personas; own answers in the script review; the chapter planned by hand; book details, pronunciations and narrator; project budget and price table; learning rules and retraining settings. The small forms of the chapter view follow (#437).
- Not covered on purpose: instructions for a Claude request (nothing saves them), what is stored on its own when the field loses focus, and buttons that start something new or rewrite the book with the text beside them (new project, series, volume or variant, import, renaming an entry, search and replace): "save and leave" would start that unseen.
- Restoring a backup drops unsaved input without a second question: the author has just confirmed that everything is replaced. The backup settings are no part of the project, so the first question says if changes to them would go as well.

## Out of scope
- New colours or a new theme.
- An onboarding tour or a global help mode.
- Changes to the backend; M30 is frontend only.
