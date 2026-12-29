# Guided interface, covers and costs in view (M33)

Status and decisions: [roadmap](../roadmap/m33-guided-ui.md). Builds on [redesign](redesign.md) (M23) and [ui-workspace](ui-workspace.md) (M30).

## Goal
BookForge has one main user, the owner, who knows every tool. It is also given away for free to authors who do not know it and need to be led by the hand. Today both see everything at once: a new book opens on "Chapters" with eleven tabs, four red crosses, a disabled button and a "Continue writing" button although there is nothing to continue.

One interface serves both. It says what comes next, groups the tools by the author's workflow and shows rarely used ones on request. The next step guides newcomers and saves the owner the search.

**Done when**
- A new user gets from an empty book to an uploaded script without knowing any tab.
- At 1440 × 900 the chapter text starts at most 320 px from the top (today 563 px).
- Every function reachable today is still reachable, and every old link still works.
- The cost of what is open is always in view.

**Not a goal:** new colours or a new theme, a UI framework, a simple/expert switch, an onboarding tour, a phone layout, any change to prompts or Claude calls.

**Would be a failure:** the owner needs more clicks for daily work than before, or a tool becomes hard to find.

## Approaches
| Approach | Trade-off |
|---|---|
| A: switch "simple / expert" | The owner's view stays as full as today, and two variants have to be maintained and tested |
| **B: one interface that follows the book (chosen by the owner)** | Larger rebuild; some tools move to a new place |
| C: tidy up plus an introduction tour | Fast, but the overload stays, and tours tend to be clicked away |

Decided by the owner: approach B; an uploaded cover is shown as the book's cover; costs stay visible at all times and follow what is open (book, series, everything); the cover is part of the project backup and of the EPUB. The owner approved this spec on 2026-12-28.

## Navigation
Five areas replace the tab bar. An area with several pages shows them in a second, quieter row; an area without a visible page is hidden. A click on an area opens its first page. Code: `area` in `projectTab.ts`, `AreaNav`.

| Area | Pages (existing route) |
|---|---|
| Overview | new, `overview`; opens first instead of `chapters` |
| Plan | Script, Outline, Story Bible, Timeline, Style |
| Write | Chapters, Variants, Search; in a translation project also Translation |
| Check | Whole book (`book`: whole-book review, editorial review of all chapters, fixes, editor import), Beta readers |
| Publish | Book info (new, `book-info`: suggestions, details, cover, content notes, appendix), Export (new, `export`: finished switch, preflight, Word, EPUB, Markdown, paperback, audiobook, English edition), KDP texts |

- The project header shrinks to one line: title, areas, Settings. The cover, labels and "Continue writing" move to the overview. The project's cost page opens from the cost display.
- Routes keep their paths. `book#export` leads to `export` and `book#cover` to the cover on `book-info`; both keep query and anchor. The preflight on `export` loads again when a change or a job started on another page ends. Links to `book` that mean the book info lead to `book-info`.
- `Ctrl+K` finds every page and action as before.
- The series note leaves the top of every page: its link goes to the overview, "use series settings" and "apply to whole series" to Settings. Notes that need attention stay on every page: budget, failed backup, plot variant, import progress, and a translation's link to its source.
- The breadcrumbs are gone: the title leads to the overview, the area and page links show where the author is, and the second row names the open chapter. The series is linked on the overview.

## Overview of a book
**Next step:** one heading, one sentence, one button. The backend decides it (`GET /api/projects/{slug}/overview`), so the rules can be tested. The first rule that applies wins:

| # | Situation | Step |
|---|---|---|
| 1 | The book is marked as finished | No step; "Finished" with a link to Export |
| 2 | Claude is writing a chapter | Open that chapter |
| 3 | No script, no outline, no chapters | Upload the script; second link "Start without a script" opens the form for chapter 1 |
| 4 | The script review blocks writing | Analyse the script, or resolve its open points |
| 5 | A chapter is not approved | The first of them with its current step: approve plan, write, check or approve, the same step the chapter's step bar shows |
| 6 | No outline, no chapters | Create the outline |
| 7 | Outline entries without a chapter | The first missing requirement (script, Story Bible, timeline), with "Plan chapter n by hand" (the next one) as second link; else create the chapters |
| 8 | Plot variant whose original is on this computer, all chapters approved | Compare with the original and adopt |
| 9 | All approved, a whole-book review is running | Say so, with a link to it |
| 10 | Open findings | Work through the fixes |
| 11 | No whole-book review of all chapters since the last approval | Start the whole-book review; if the last report cannot be read, the sentence says so, because the review costs money |
| 12 | Otherwise | Export the book |

Open findings come before the next review (decided by the owner on 2026-12-28): every fix means another approval, so the other way round each single fix would lead to another paid review.

A review counts (rule 11) only if Claude's part of it succeeded: one that failed, or was left out on purpose, did not read the whole book. It covers the texts as they were when it began (`read_at` in the report): a chapter approved again while it ran is not reviewed.

Rule 7: the timeline counts as filled with time information in the script analysis, a chapter's time, or an event with a time that the author confirmed on the timeline page. The last one is all that page offers before there is a chapter. "The next chapter" has the number after the highest one; a gap in the numbers is no missing chapter.

Translation projects use rules 1, 2, 5 and 12 (they have no fix queue). While a batch translation runs, they say so before rule 5: its chapters exist already, still empty. If the job failed (see [translation](translation.md)), `translation_failed` leads to the Translation tab as long as a chapter has no text. Before rule 12, a translation without chapters, or without one the original has approved, says "translate": there is nothing to export yet.

**A part that cannot be read** (a damaged file or row) is logged and never hides the rest: the chapters are always listed, and its row under "Waiting for you" says that it cannot be read. It never counts as done. Where the step depends on it, the step says so and leads to the backups in Settings (`unreadable`); an unreadable review report counts as no review, and the step then says why it suggests one (`report_unreadable`). If a translation or plot variant depends on its original and that cannot be read (`project.yaml` or `project.db`), the step names the original (`original`: slug and title, or the slug alone) and leads to the original's settings (`original_unreadable`): the book itself is fine. With a damaged `project.yaml` those do not open (`opens` is false, #560); the step then says how to put the file back from a backup and leads to the book's own settings, which name the backup folder. The original is only read, never created or migrated (`_approved_in`); after a power cut SQLite may first undo a write that was cut off. Wrong SQL is raised as an error of the program, and a locked database answers `overview.busy`: neither is called damaged. A finding whose chapters cannot be read is left out of the counts in the chapter list and logged. A volume whose `series.db` is damaged keeps its chapter list, too.

"Claude is writing" includes the autopilot. Without an outline nothing says which chapter is the last one, so rules 9 to 12 then offer "Plan chapter n by hand" as second link.

Rule 11 is a suggestion: Export stays reachable at any time, and nothing here starts Claude or approves anything by itself.

**Below it**
- New book (no chapter yet): the four areas with one sentence each, the current one marked, and below them what is waiting, if anything is. A book whose script changed later (rule 4) keeps its chapter list.
- Otherwise: all chapters with their status, and "Waiting for you" with proposed Story Bible entries, proposed timeline and relationship changes, open findings and book info suggestions. A row without entries is left out. A variant leaves out what it cannot change (shared chapters); a translation has only the Story Bible row. Recent activity opens on request.

**Code:** `backend/app/overview/` (rules and counts; it only reads), `OverviewTab`, `OverviewStep`, `OverviewLists`, `overviewSteps.ts` (where each step leads; `stepUrl` is the whole address, as a step can lead to the original). `chapter_step` in the backend and `currentStep` in `ChapterSteps.tsx` decide the chapter's step separately; `e2e/39-overview.spec.ts` compares them for every state. The page loads again after every request that changes something and when a job ends (`useCostUpdates`).

## Covers
Built in slice 1; code and details: [export](export.md#cover-m33).

- **Upload** in the overview and under Book info; replace the same way. Removing asks first.
- **Formats:** JPEG and PNG, up to 20 MB, checked by content, not by file name. Anything else is refused with a clear message. A picture less than 1,000 px high is accepted with a note that it is small for a shop. Check KDP's current cover rules while building.
- **Shown** wherever the book appears: home page, overview, series, sidebar. The whole picture, never cropped. Lists load a small version, so a large file does not slow the page.
- **Without a cover:** a placeholder with the title in serif on a colour derived from the book, stable and different between books.
- **Storage:** a file in the project folder, not a field in `project.yaml`, so an older BookForge still reads the project. The project answer carries a value that changes with the picture, for the browser cache; it is never written to `project.yaml`.
- **Backup:** the archive already contains the whole project folder, so the cover is included without a new format version. A test exports a project with a cover, imports it and compares the picture. Restoring a backup without a cover leaves the book without one.
- **EPUB:** embedded as the cover image and first page. Tried with the bundled pandoc on 2026-12-28 (`--epub-cover-image`); no new dependency. Without a cover, the preflight shows a note and the export still works.
- **Not** in the Word file, Markdown or the paperback PDF: KDP takes those covers separately.
- **Plot variants** get a copy; the copy list in `variants/create.py` names its files one by one, so the cover has to be added there. Adopting a variant keeps the original's cover. **Translations** have their own cover, because the title on it differs.

## Costs always in view
The display at the bottom of the sidebar follows what is open; a click opens the details.

| Open | Shown | Opens |
|---|---|---|
| A book, any of its pages | Cost of this book so far, with a bar if it has a budget | Cost page of the book |
| A series | Cost of this series so far | Series page, cost per volume |
| Anything else | Cost of all books so far | Global cost page |

- Book and total exist already. New: `GET /api/series/{slug}/costs` with the total and one row per volume.
- A series counts its volumes, their plot variants (as each book does today) and their translations. A volume missing on this computer counts with what was recorded here. A book removed from the series no longer counts.
- Writing a volume recap is booked to no book today and would be missing. From now on it is booked to its volume; it then counts towards that book's budget. Older recap calls stay in the overall total only.
- The display loads only when another book is opened today. It also has to update when a background job ends and after a direct Claude request.
- In the narrow sidebar (up to 900 px) the display is hidden today; it then shows the amount alone.
- If loading fails, the last amount stays, or a dash if there is none. It never shows 0 for unknown.

## Chapter view
- One bar below the header: back to all chapters, steps, word count, the current step's button. In narrower windows it stays on one line as long as possible: the word count becomes "1234/3000", then the steps other than the current one become dots.
- An approved scene plan no longer takes a card above the text. "Scene plan" in the tool rail opens it in its old place, beside any open tool, and BookForge remembers whether the author left it open. Until the plan is approved it stays above the text as today; a translation has no plan and keeps its card with title and original there. `?panel=plan` and a `Ctrl+K` action open it. The entry counts Claude's questions without an answer. Unsaved input in it (an answer, title, notes or scene plan, also when the chapter was approved in another tab) keeps the plan open when it is approved, and an error in it opens it (`useScenePlan`). A chapter accepted in another tab shows its new text and keeps only what is unsaved here; reopening it, accepting a located fix or having Claude fix a logic issue or expand the chapter asks before input is dropped, and dismissing an issue keeps it. "Edit plan again" always shows the card unfolded. A plan card that the author folds before the approval marks unsaved input in its heading. The page scrolls to the plan only when it opens or a new link asks for it.
- The rail shows Scene plan, Check, Revise, Editorial review and Versions. Autopilot, Beta readers, Style model and Story Bible proposals follow under "More tools". The list opens by itself if one of them is requested by a link, is running or has something new, and it remembers whether the author left it open. So the owner opens it once. "Something new" is what the tools count: names waiting as Story Bible proposals. Opening by itself is not remembered. Once the author closes the list, only a new reason opens it again while the page stays open; when the chapter is opened or loaded again, every reason that still holds counts as new, so waiting names are not forgotten (`useRememberedOpen`).
- An entry of the rail, also "More tools" while closed, marks unsaved input in what is closed (`InputScope`).
- Saving, unsaved input, locks while Claude writes and the layout below 1200 px stay as they are (M30).

## Home page and series
- **Home:** the last book with its next step, then all other books as covers. "New" opens New book, New series and Import project. Totals and activity move into a closed section at the end.
- **Settings page** (`/settings`, bottom of the sidebar, also in `Ctrl+K`): theme, language, context sync, system status. A missing API key also shows on the home page, because nothing works without it. A dot marks the sidebar entry for a missing key, an unreachable backend, a failed sync, a book that cannot be read, and a spell check that is not running although it has run on this computer before: it is optional, so without it nothing is wrong (`systemStatus.ts`). The offline demo needs no key.
- **A book that cannot be read** (damaged or locked `project.yaml`) hides only itself: `GET /api/projects`, the jobs and the activity leave it out (`readable_projects`), `GET /api/health` names it, and the home page names its folder. Whatever changes other books still fails on it (`list_projects`), so it is never taken for missing. So do the costs of a series unless it is one of the volumes: it may be a translation, and no sum is better than one that is too low.
- **Series:** volumes as a list with cover, state and cost. Recap, order and removing are in a menu per volume (`ui/Menu.tsx`); a volume that is not on this computer has only removing in it, one that cannot be read has no menu, as it must not lose anything. The note about an outdated recap and the import progress stay visible. Series Bible (`#series-bible`, the number of entries in its heading) and series settings (`#series-settings`) follow in closed sections; the link in a volume's Story Bible opens the first. Leaving the page also asks about the typed title of the next volume (`useCreateForm.ts`).

## Calmer pages
- Plain information looks neutral (`.hint`). The warning colour (`.hint.warn`) is only for what needs the author's attention: something failed, is out of date, exceeds a limit, will be lost or is not saved.
- One sentence of explanation per section; the rest moves into the info tip of the heading or, without one, behind the sentence (`ui/Intro.tsx`). No information is dropped.
- Rare options start closed: genre guidelines, context budget and automatic backup in Settings; limits, threads and setups in the outline once they are filled in; cover briefing and A+ content in KDP texts. A closed section shows its state in the heading ("14 of 14 rules active"). A section with an error or unsaved input never closes by itself. Code: `ui/Collapsible.tsx`.
  - It opens by itself for a link to `#<id>`, a failed save, a field that cannot be saved as it is, and in the outline for new proposals; automatic backup also when a backup failed or the folder cannot be read. That is not remembered; what the author opens or closes is, for all books. Limits, threads and setups without content start open, unless the author closed them.
  - Closed, its heading also says that input in it is not saved.
- Unmet requirements read as open steps, not as red errors: planning, script review and the check before the export ("To do" instead of "Error").
- Light and dark theme, German and English, keyboard use and contrast (4.5:1) apply to every slice.

## Look
Layout from the approved mockups; colours, fonts and radii come from the existing tokens.
- **Header:** one line about 60 px high: book title in serif, the areas as text links with the active one underlined in the accent colour, Settings at the right end.
- **Overview:** a centred column (about 1,040 px, 880 px for a new book) with generous space. On top the cover (about 120 px wide) with "Change cover" below it, beside it "Your next step" in the accent colour, a large serif heading, one sentence, one filled button. Below, chapters on the left (about 3/5) and "Waiting for you" on the right (2/5), as rows with hairlines instead of cards.
- **Chapter:** the bar with the steps directly below the header. The text stands on the plain surface without a frame, at most about 640 px wide; the tools are a quiet text list on the right.
- **Home:** "Your books" in serif with the "New" button, the last book large, the others as covers (about 132 px wide) with title and state below.
- **Series:** one row per volume with cover, title, state and cost.
- **Sidebar:** the cost display is a small box at the bottom: label, amount, "of <budget>" and a thin bar if there is a budget.
- One filled button per screen; everything else is a link or a quiet button.

## Left to the builder
File and component names, the placeholder palette (contrast checked in both themes), exact spacing, how the small cover is made (PyMuPDF is already there) and how the cost display learns that a job has ended.

## Tests
- Backend: each rule of the next step; series costs with a variant, a translation and a missing volume; cover upload, replacement, refusal, backup round trip, variant copy and EPUB content.
- End-to-end: new book to uploaded script; every old route and `book#export`; the cost display in a book, a series and on the home page; "More tools" opened by a link.
- Tests that open `/projects/<slug>` and expect the chapter list have to name `chapters`.

## Slices
A slice starts from `main` once everything in "Depends on" is merged. 1 and 2 bring something visible early and are independent of the rebuild; 3 waits for 1 because both touch the Book tab.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Spec | this file, roadmap file | – | claude/guided-ui-0-spec |
| 1 | Covers | storage, upload, display in today's pages, placeholder, backup test, variant copy, EPUB (~500 LoC); independent review | 0 | claude/guided-ui-1-covers |
| 2 | Costs in view | series costs, recap booking, sidebar display and its updates, cost per volume on the series page (~300 LoC) | 0 | claude/guided-ui-2-costs |
| 3 | Split the Book tab | mechanical, no behaviour change | 1 | claude/guided-ui-3-split-book |
| 4 | Areas | slim header, areas, Book info and Export pages, redirects (~500 LoC); cover, "Continue writing" and the series note stay in the header until slice 5 | 1, 3 | claude/guided-ui-4-areas |
| 5 | Overview | next step, waiting list, new first page; the header becomes one line (~600 LoC) | 4 | claude/guided-ui-5-overview |
| 6 | Chapter view | one bar, scene plan and "More tools" in the rail (~250 LoC) | 4 | claude/guided-ui-6-chapter |
| 7a | Move the parts of the home and series page | mechanical, no behaviour change: forms, cards and rows get files of their own | 1, 2, 5 | claude/guided-ui-7a-move |
| 7b | Settings page | `/settings` with theme, language, sync and system status, mark in the sidebar; a book that cannot be read hides only itself (~330 LoC) | 7a, 8 | claude/guided-ui-7b-settings |
| 7c | Series | list of volumes with a menu each, closed Series Bible and settings (~470 LoC); independent review | 7b | claude/guided-ui-7c-series |
| 7d | Home | last book with its next step, covers, "New" menu, closed totals (~630 LoC); independent review; closes the milestone | 7c | claude/guided-ui-7d-home |
| 8 | Calmer pages | neutral notes, shorter texts, closed sections (~400 LoC) | 4 | claude/guided-ui-8-calm |

Slice 6 of [M32](costs.md) (switches and presets) also touches the cost pages; whichever of it and slice 2 comes second starts from the merged state of the other. Each slice updates the guide pages whose "Where to find it" it changes. Slice 7 was split into 7a to 7d on 2026-12-28 because of its size. After slice 7d an owner check: someone who does not know BookForge creates a book and uploads a script without help.
