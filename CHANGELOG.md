# Changelog

All notable changes to BookForge. Versions follow semantic versioning as described in
[docs/releasing.md](docs/releasing.md). Sections are written by the release PR; do not edit
them by hand in feature PRs.

<!-- releases -->

## 1.24.0 (2026-12-29)

### Features

- [2/3] Merge the duplicates of an imported book (PR #611)
- [1/3] Queue Claude tasks of all books and change their order (PR #602)

## 1.23.0 (2026-12-29)

### Features

- [7c/8] List the volumes of a series with a menu each, close the Series Bible and settings (PR #594)
- [1/3] Review an imported book on one page (PR #596)
- [7d/8] Show the last book with its next step and all others as covers on the home page (PR #599)

### Fixes

- Record declined attempts and deleted translations, and count measured characters per token (PR #603)
- Keep unsaved chapter notes and running exports, shorten the findings intro, speed up the blurb check (PR #605)

## 1.22.0 (2026-12-29)

### Features

- [7b/8] Settings page for BookForge, and a damaged book hides only itself (PR #590)

### Fixes

- Keep unsaved input of an accepted chapter when a logic issue is dismissed, and ask before it is dropped (PR #581)
- Never pay for the same translation twice (PR #583)
- End every lost batch, and pay for no chapter or batch twice (PR #585)
- Keep English names and weights typed in a list when the page is left (PR #593)

## 1.21.0 (2026-12-28)

### Features

- [5/8] Open every book with an overview of its next step, with a header of one line (PR #545)
- [6/8] Give the chapter text the page: one bar, scene plan and "More tools" in the rail (PR #547)
- [8/8] Calm the pages: neutral notes, one-sentence explanations, closed sections (PR #552)
- [1/2] Pin chapters of the outline so that a new proposal keeps them (PR #574)
- [2/2] Show the story matrix from the outline on and let Claude plan it again (PR #576)

### Fixes

- Give the derived plan and the clarifying questions room to think (PR #543)
- Keep unsaved texts of the appendices and content notes when leaving the page (PR #548)
- Correct the next step and unreadable parts of the overview of [5/8] (PR #550)
- Correct unsaved input, page jumps and narrow windows on the chapter page of [6/8] (PR #555)
- End lost translation batches and name what the overview cannot read (PR #557)
- Read the series once for the list of all projects (PR #566)
- Read odd model answers and blurbs without slow regexes (PR #571)

## 1.20.0 (2026-12-28)

### Features

- [6/6] Run craft, timeline and entity checks on cheaper models and offer three cost presets (PR #516)
- [2/8] Show the cost of the open book, series or all books in the sidebar (PR #519)
- [1/8] Store, show and export a cover for every book (PR #522)
- [4/8] Group the pages of a book into areas, with Book info and Export as pages of their own (PR #536)

### Fixes

- Give the outline and the whole-book review room for complete answers (PR #530)
- Fit kept threads and setups to a newly generated outline (PR #534)
- Keep names, plot and remarks out of the content notes (PR #538)
- Keep expanded chapters below the chapter maximum (PR #541)
- Index the style examples of a book one run at a time (PR #542)

## 1.19.1 (2026-12-28)

### Fixes

- [3/6] Share the prompt cache between passages, variants and planning calls (PR #513)

## 1.19.0 (2026-12-27)

### Features

- [4/6] Run the whole-book review as a batch by default and ask refused batch parts once more (PR #503)
- [5/6] Show costs per function, an outlook to the end of the book and model settings per function (PR #506)

### Fixes

- Show a failed automatic backup on every page of the project, and delete a series with volumes that are not on this computer (PR #490)
- Keep the series Bible right when a volume leaves, joins or moves, and go on without the last volume (PR #495)
- Name the entries a moved volume no longer sees, and close gaps in imports and translations of a series (PR #499)
- [1/6] Record every Claude call per call profile, refuse cut answers and allow profile overrides (PR #500)
- Use only checked project names in paths when a volume leaves its series (PR #512)

## 1.18.0 (2026-12-26)

### Features

- [9/12] Delete single backups in the app, and ask before unsaved backup settings are lost (PR #473)
- [7/12] Ask before any unsaved input of the chapter view is lost, and refresh the chapter on return (PR #479)

### Fixes

- [11/12] Let genre recipes switch off single rules, with their review criteria (PR #480)
- [8/12] Keep files whole when a write or an import is interrupted, and show errors instead of empty results (PR #475)
- Finish backups, imports and deleting a series as a whole, and name what is in the way (PR #485)
- Keep unsaved input when an action on the same page would close or replace its form, or ask first (PR #489)

## 1.17.0 (2026-12-25)

### Features

- [3/12] Ask before unsaved input in the outline, KDP texts, style and settings is lost (PR #458)
- [4/12] Let Claude finish a chapter text in the background when the page is left (PR #470)

### Fixes

- [2/12] Keep outdated Claude answers and repeated approvals from leaving wrong plot data (PR #455)
- Show the downloads of the start scripts instead of an empty window (PR #462)
- Install frontend packages with npm ci in the start scripts (PR #466)
- [1/12] End a cancelled stream while Claude thinks, and lock a chapter in every page while its approval or scene plan runs (PR #459)
- [5/12] Treat plot variants like deleted chapters and wait for the steps after an approval (PR #467)
- [6/12] Ask before unsaved input in the remaining forms is lost, and before an edited proposal is replaced (PR #468)

## 1.16.5 (2026-12-24)

### Fixes

- Close a streamed answer as soon as the client goes away (PR #447)

## 1.16.4 (2026-12-24)

### Fixes

- Keep the backups of a former book apart from those of a new project (PR #431)
- Lock the chapter text during an approval and the scene plan during its generation (PR #433)
- Ask before a chapter with unsaved input is left (PR #436)
- Reopen threads and setups when the chapter that closed them is deleted (PR #440)

## 1.16.3 (2026-12-23)

### Fixes

- [R23] Read project files safely while they are saved (PR #410)

## 1.16.2 (2026-12-23)

### Fixes

- [R21] Remove findings of a deleted chapter (PR #398)
- [R20] Never carry form input from one project to another (PR #399)

## 1.16.1 (2026-12-23)

### Fixes

- [R03] Keep marketing edits made while Claude writes (PR #386)
- [R02] Delete all data of a chapter with the chapter (PR #387)
- [R01] Keep unsaved chapter text when the chapter reloads (PR #393)
- [R04] Never approve text that changed during the approval (PR #391)
- [R19] Never delete safety backups automatically (PR #394)
- [R22] Keep typed spaces at the end of the chapter text (PR #403)

## 1.16.0 (2026-12-22)

### Features

- Add a pronunciation lexicon and an audiobook script export (PR #365)
- [2/5] Create and write plot variants (PR #369)
- [3/5] Compare plot variants (PR #372)
- [4/5] Update and discard plot variants (PR #373)
- [5/5] Adopt plot variants (PR #374)

### Fixes

- Keep a restored volume's data at the right series entries (PR #361)
- Keep a moved plot variant's data at the right series entries (PR #371)
- Keep appendix texts of entries that join a series, wrap the header buttons on narrow windows (PR #377)
- Keep translated names of entries that join a series, forget leftovers of a former series (PR #380)
- Keep restored translations and renamed volumes at the right series entries (PR #381)

## 1.15.0 (2026-12-22)

### Features

- Show the age recommendation in the KDP texts tab and pass it to the blurb prompt (PR #346)
- Import an editor's Word file with tracked changes and comments (PR #351)
- Add voice profiles for characters and a dialogue check (PR #354)
- Add a relationship graph and a list of places to the timeline (PR #359)

### Fixes

- Rename a character in KDP, appendix and content notes texts too; open the exact search hit (PR #348)
- Fit the project tabs on common screens, align a checkbox and correct ten info texts (PR #349)
- Shade only paragraphs that really stray from the style profile (PR #350)
- Cover accepting and rejecting editor changes in the offline e2e suite (PR #356)
- Keep timeline states of characters that move to the series Bible (PR #357)

## 1.14.0 (2026-12-10)

### Features

- Add a paperback PDF for KDP Print, typeset locally with Typst (PR #330)
- Verify KDP Print constants and add trim size 5.06x7.81 (PR #337)

### Fixes

- Give English books English style-guide prompts and chapter headings (PR #336)
- Let the German genitive follow the new name when renaming (PR #338)

## 1.13.0 (2026-12-09)

### Features

- Add book-wide search, replace and Story Bible rename (PR #317)
- Add appendices (characters, places, glossary, Previously) to the book export (PR #321)
- Add content notes and an age recommendation to the Book tab (PR #325)
- Add cover briefing and A+ content to the KDP texts tab (PR #328)

### Fixes

- Give every JSON write its own temporary file and retry Windows file locks (PR #324)

## 1.12.0 (2026-12-08)

### Features

- [3/4] Cut LLM token cost without quality change (PR #302)
- [4/4] Cap growing prompt context (PR #310)
- Always-include flag for series Bible entries (PR #313)
- Batch mode for the craft review of all chapters (PR #314)

## 1.11.0 (2026-12-07)

### Features

- Ship releases to users via branch stable instead of main (PR #293)

## 1.10.0 (2026-12-07)

### Features

- Mark books as finished and show series progress (PR #281)
- [2/4] Explain every feature with info tips and tab descriptions (PR #287)
- [3/4] Chapter workspace: editor with tool rail and step bar (PR #289)
- [4/4] Breadcrumbs, palette actions and labelled settings (PR #291)

### Fixes

- [1/4] Calmer editorial look for the frontend (CSS only) (PR #285)

## 1.9.2 (2026-12-06)

### Fixes

- Keep unsaved edits when a late load arrives (outline, marketing, style, costs) (PR #276)
- Run the book import as a server job so finished imports are listed (PR #278)
- Move the remaining Claude calls to complete_model (PR #280)

## 1.9.1 (2026-12-06)

### Fixes

- [4/5] Share job polling and chapter saving across frontend components (PR #266)
- [3/5] Register background jobs in one place and clean up data when a chapter is deleted (PR #271)

## 1.9.0 (2026-12-05)

### Features

- Give every genre a local style model through six style families (PR #262)

### Fixes

- Keep the chapter-context cache across Bible changes, test auto-fix offline end to end, and allow a budget of 0 (PR #260)

## 1.8.1 (2026-12-05)

### Fixes

- Fix seven UI defects found while testing the owner checks (PR #257)

## 1.8.0 (2026-12-05)

### Features

- [3/4] Cache the book context for one hour and price 1-hour cache writes (PR #243)
- [4/4] Run summaries, entity extraction and tracking on the review model (PR #238)

### Fixes

- [2/4] Split the book system prompt into stable and changing cache blocks (PR #240)

## 1.7.0 (2026-12-05)

### Features

- [1/3] Show the chapter scene plan as a board of scene cards (PR #226)
- [2/3] Add a chapter briefing with the previous ending, due threads and character states (PR #228)
- [3/3] Add a story matrix of chapters against characters, threads and setups (PR #230)

### Fixes

- List autopilot runs interrupted by a restart in the job list (PR #223)
- Count German genitive names in the story matrix and fix the untitled chapter tooltip (PR #234)
- Skip German nouns close to a Bible name in the name check without LanguageTool (PR #235)

## 1.6.0 (2026-12-04)

### Features

- [1/3] Mark check and whole-book findings right in the chapter editor (PR #203)
- [2/3] Shade paragraphs that stray from the style profile in the chapter editor (PR #214)
- [3/3] Add a focus mode to the chapter editor with a quiet word-target progress (PR #222)

### Fixes

- Keep scene-plan and book-review job state across a backend restart (PR #219)

## 1.5.1 (2026-12-04)

### Fixes

- Skip prototype keys in the i18n resource merge (CodeQL prototype pollution) (PR #208)
- Remove the redundant emoji range from the marketing emoji regex (CodeQL) (PR #210)
- Keep the InfoTip popover inside the viewport at the screen edges (PR #211)

## 1.5.0 (2026-12-04)

### Features

- [1/2] Extend the genre catalogue to 12 fiction genres with subgenre style rules and decouple the style model from the genre (PR #198)
- [2/2] Add genre combination recipes and info icons to the genre settings (PR #205)

### Fixes

- Remove polynomial backtracking from the chapter diff sentence splitter (CodeQL ReDoS) (PR #202)

## 1.4.0 (2026-12-04)

### Features

- [1/4] Show autopilot runs as a timeline with gate charts and per-round diffs (PR #185)
- [2/4] Add a job registry listing every background process across projects (PR #188)
- [3/4] Show background jobs in a sidebar tray with a shared progress display (PR #191)
- [4/4] Run scene plans and the whole-book review as background jobs (PR #196)

### Fixes

- Make slug and language validation explicit in backup export and genre loading (CodeQL path injection) (PR #194)

## 1.3.0 (2026-12-04)

### Features

- [1/4] Add clarifying questions before a chapter draft (backend) (PR #175)
- [2/4] Add the clarifying questions card to the chapter view (PR #177)
- [3/4] Offer resolution options for whole-book findings as decision cards (PR #179)
- [4/4] Rewrite a passage in up to three variants side by side (PR #180)

## 1.2.0 (2026-12-04)

### Features

- Add repeated phrases from the whole-book review as an auto-fix source (PR #169)
- [1/3] Split the draft context into named sections and add a context report (PR #170)
- [2/3] Add the context inspector before a chapter draft (PR #172)
- [3/3] Show draft phases, the current scene and real usage while a chapter is written (PR #173)

## 1.1.1 (2026-12-04)

### Fixes

- Count thinking tokens when an aborted stream is recorded (PR #165)

## 1.1.0 (2026-12-04)

### Features

- Retry fix verification and keep resolved fixes visible (PR #151)

### Fixes

- Fix small UI and wording inconsistencies (PR #149)
- Show costs this month, record aborted streams and prune the activity log (PR #157)
- Remap thread and setup chapters when the outline is reordered (PR #155)
- Build the beta reader report in the background and persist book import state (PR #158)
- Analyse long scripts in chunks (PR #154)
- Revert openapi-typescript to 6.7.6 to fix frontend npm ci (PR #156)

## 1.0.2 (2026-12-04)

### Fixes

- [2/4] Consolidate backend plumbing and register approval hooks per feature (PR #104)

## 1.0.1 (2026-12-04)

### Other changes

- [1/4] Split oversized files, share backend test helpers and trim agent docs (PR #100)

## 1.0.0 (2026-12-03)

### Other changes

- M1: Projekte, Script-Import und Story Bible (PR #1)
- M2: Bibliothek und Stilprofil (PR #2)
- Roadmap als gemeinsame Grundlage (PR #3)
- M3: Kapitel-Pipeline (PR #4)
- Windows: Start per Doppelklick (PR #5)
- M4: Prüfungen pro Kapitel (PR #6)
- M5: Gesamtprüfung und Export für Kindle Create (PR #7)
- M6: Übersetzung Deutsch nach US-Englisch (PR #8)
- M7: Lernen aus Korrekturen (PR #9)
- M8: Lokales Stilmodell (PR #10)
- Markdown-Export unter Windows mit LF-Zeilenenden (PR #13)
- Script: EPUB und PDF als Eingabe unterstützen (PR #14)
- M10: Kontext-Sync zwischen Geräten über ein privates GitHub-Repo (PR #12)
- M9: Genre pro Projekt (Fantasy/SciFi), Genre-Richtlinien und Stilmodell je Genre (PR #11)
- Translate documentation to English and add step-by-step setup guides (PR #15)
- Add rule: never open pull requests automatically (PR #16)
- Add pull request structure rules to CLAUDE.md (PR #17)
- Add whole-book outline, plot threads and setups to the chapter pipeline (M11) (PR #24)
- Add KDP listing texts tab with blurb, keywords and categories (M15) (PR #23)
- M16: Version diff and passage rewrite (PR #21)
- Allow mixed genres per project: main genre plus mixed-in genres (PR #25)
- M12: Timeline and character state (PR #18)
- M17: Editorial craft review per chapter (PR #22)
- Add troubleshooting guide for in-app errors and a dedicated "credits used up" error (PR #26)
- Show extracted script information and require resolving script contradictions before writing (PR #27)
- Add series support: shared settings, series Bible, volume recaps and shared glossary (M18) (PR #28)
- Translate remaining German code comments to English (PR #29)
- Split ROADMAP specs into docs/features, add module map and per-area CLAUDE.md, merge setup guides (PR #30)
- M14: Project backup and restore (PR #19)
- Add cost and token tracking with price table, estimates and project budgets (M13) (PR #20)
- Generate frontend API types from OpenAPI, split i18n per feature, move prompts to YAML (PR #31)
- Refactor shared patterns: useApi hooks, JSON column helper, SQLite migrations, LLM task helpers, file splits (PR #32)
- Apply shared helpers to series, backup and costs code and fix the finetune prompt test (PR #33)
- Derive the book outline, plot threads and setups from the script and make their chapters editable (PR #35)
- Point new frontend components to the useApiData/useAction hooks in CLAUDE.md (PR #37)
- Create Story Bible entries and a story timeline from the script (PR #36)
- Add chapter planning ahead, per-chapter review workflow and logic error fixes (PR #34)
- Move frontend loading and error handling to the useApiData and useAction hooks (PR #38)
- Use useAction for chapter planning in ChaptersTab and name SeriesCard as the hooks template (PR #40)
- Add chapter autopilot with quality gates, targeted passage rewrites and cost limits (M19) (PR #39)
- Replace the MIGRATIONS lists with one numbered file per migration step (PR #41)
- [1/3] Add a multi-PR workflow with vertical slices and a fixed merge order (PR #42)
- [2/3] Add rules for when and how to split pull requests (PR #43)
- [3/3] Reduce PR noise: mark api.gen.ts as generated and check locally before pushing (PR #44)
- [1/3] Merge api.gen.ts as binary and document cheap conflict resolution (PR #45)
- [2/3] Discover API routers automatically instead of listing them in main.py (PR #46)
- [3/3] Split frontend api.ts into one call file per feature (PR #47)
- Hide lockfiles and generated API types from Claude and drop mandatory ROADMAP reading (PR #48)
- [1/5] Split ChapterView.tsx into section components (PR #49)
- [2/5] Split index.css into per-feature stylesheets (PR #50)
- [3/5] Split translation/service.py into glossary and batch sub-modules (PR #51)
- [4/5] Split OutlineTab.tsx into card components (PR #52)
- [5/5] Split autopilot/service.py into sub-modules (PR #53)
- [1/3] Add a 15 KB source file size limit and lint check (PR #54)
- [2/3] Split ChapterView.tsx into an editor component and an actions hook (PR #55)
- [3/3] Split backup/archive.py into layout, pack and unpack modules (PR #56)
- [0/5] Add M20 whole-book review auto-fix spec and slice plan (PR #57)
- [1/5] Split the review section out of BookTab.tsx (PR #58)
- [2a/5] Located passage fixes for logic issues (PR #59)
- [2b/5] Locate fallbacks for passage fixes (PR #60)
- [1/6] Move how-tos from CLAUDE.md into on-demand project skills (PR #61)
- Let feature i18n files add their own error texts (recursive i18n merge) (PR #63)
- Let project tabs register themselves instead of listing them in ProjectPage (PR #62)
- Track schema migrations by name instead of sequential numbers (PR #64)
- [3/5] Propose all passage fixes from the Book tab (PR #65)
- Fix migration-tracking tests that hardcode project DB version 7 (PR #66)
- [2/6] Speed up CI with path filters and xdist, add scripts/check (PR #67)
- [5/6] Generate api.gen.ts at build time instead of committing it (PR #68)
- [4/5] More sources for passage fixes: threads, setups and state conflicts (PR #69)
- Let an approved multi-PR slice series open its PRs and start follow-up slices on merge (PR #70)
- [5/5] Verify accepted passage fixes and ignore dismissed findings (PR #71)
- Mark M20 slice 5 as merged in the autofix slice table (PR #72)
- [0/3] Add M21 simulated beta readers spec and slice plan (PR #73)
- [1/3] Add beta reader personas with suggestion and editing (PR #74)
- [2/3] Add the beta reader reading run, engagement curve and report (PR #75)
- [3/3] Add the beta reader chapter panel and hand findings to the auto-fix (PR #76)
- Replace the fixed 500-line PR limit with logic-line bands and merge rules (PR #77)
- [0/4] Add the M22 automatic style-model retraining spec and slice plan (PR #78)
- Reinstall frontend packages in the start scripts when package.json changes (PR #79)
- Keep start.ps1 running when Docker Desktop is not running (PR #80)
- [1/4] Cache neutral versions per passage and prefer new passages over the cap (PR #81)
- [2/4] Add versioned style-model adapters with activate, rollback and server unload/load (PR #82)
- [3/4] Run style-model retraining in WSL2 with held-out evaluation and safe swap (PR #83)
- [4/4] Add automatic style-model retraining triggers, scheduler and settings (PR #84)
- Add a 'Fetch current prices' button to the price table on the Costs page (PR #85)
- [1/5] Split base.css into tokens, layout and components stylesheets (PR #86)
- Import finished books as series volumes (PR #88)
- [2/5] Add design tokens, Inter and a light/dark theme toggle (PR #87)
- [3/5] Add sidebar app shell and grouped project tabs (PR #89)
- [4/5] Add KPI dashboard, UI primitives and a Ctrl+K command palette (PR #90)
- [5/5] Fix display defects across all pages and add a focused chapter reading column (PR #91)
- [1/2] Add word and chapter limits to book planning (PR #92)
- [2/2] Add an expand action for chapters below their word target (PR #93)
- Suggest book info after book import and script upload (PR #94)
- Add a project activity feed to the dashboard and chapter overview (PR #95)
- Update the README with an explained feature list and require README updates in PRs (PR #96)
