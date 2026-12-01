# BookForge Roadmap

This file is the shared basis for all work sessions. New sessions read it first, together with `CLAUDE.md` and `README.md`.

## Goal

A locally running tool that writes books chapter by chapter, using the author's style, an (incomplete) script and fixed rules.

- Every chapter is approved manually before the next one is written.
- The tool invents missing characters, places and terms. They go into the Story Bible and apply to all later chapters.
- At the end, logic, spelling and style checks run over the whole book.
- The system learns from the author's corrections and later through fine-tuning.
- Result: a DOCX file that can be imported directly into Kindle Create and published via KDP.

## Fixed decisions

| Topic | Decision |
|---|---|
| Language model | Claude API, default Claude Opus 5.5, model IDs configurable in `.env` |
| Interface | Local web UI (React + Vite), switchable between German and English |
| Backend | Python 3.12, FastAPI, uv |
| Book language | Primarily German; translation German to English as a separate feature |
| Script | Markdown, text, EPUB or PDF files (EPUB/PDF are converted to Markdown on upload) |
| Own style | Own texts count three times as much as reference books by default |
| Fine-tuning hardware | RTX 3060 with 12 GB |
| Data | Everything in `data/` (gitignored). Books, manuscripts and keys never go into the repository |
| Git | Every change via branch and PR. Only the owner merges (see `CLAUDE.md`) |
| Repository language | Documentation, PRs, PR descriptions, review comments and technical notes are in English |
| Export | DOCX for Kindle Create, plus Markdown and EPUB |

## Milestones

| | Content | Status |
|---|---|---|
| M0 | Scaffolding, CI, repository rules | done |
| M1 | Projects, script import, Story Bible, German/English UI | done |
| M2 | Library (PDF/EPUB/TXT/MD), style metrics, style profile, style guide | done |
| M3 | Chapter pipeline: scene plan, draft, revision, approval | done |
| M3.1 | Chapter planning ahead, review workflow per chapter, fixing logic errors from the whole-book check | in review |
| M4 | Per-chapter checks: LanguageTool, sentence lengths, word lists, names | done |
| M5 | Whole-book checks and Kindle Create export | done |
| M6 | Translation German to English with glossary | done |
| M7 | Learning from feedback | done |
| M8 | Fine-tuning a local model | done (training locally in WSL2) |
| M9 | Genre per project (fantasy/sci-fi), genre guidelines, style model per genre | done |
| M9.1 | Mixed genres: main genre plus mixed-in genres (e.g. LitRPG) | done |
| M10 | Context sync between devices via a private GitHub repository | done (guide: docs/sync.md) |
| M11 | Book outline, plot threads and setups (foreshadowing) | in review |
| M12 | Timeline and character state per chapter | in review |
| M15 | KDP listing texts: blurb, tagline, keywords, categories, author bio, excerpt | in review (rules: docs/kdp-marketing.md) |
| M16 | Version diff and passage rewrite | in review |
| M17 | Editorial craft review per chapter: metrics, pacing chart, Claude's editorial comment | in review |

## Planned features in detail

### Script review (extends M1, done)
- After uploading, Claude analyses the whole script automatically and the Script tab shows what was extracted: summary, named characters/places/terms (with a marker if already in the Story Bible and a button to adopt them), plot points, timeline, world rules and open gaps.
- Contradictions within the script or against the Story Bible are listed with the passages involved and two to three suggested resolutions. The author picks one, writes their own, or marks it as intentional.
- Scene plans, drafts and the outline proposal (M11) are blocked (`script.not_analyzed`, `script.changed`, `script.unresolved_contradictions`) until the current script has been analysed and no contradiction is open. Projects without a script are not affected.
- Resolutions are stored as decisions in `data/projects/<slug>/script_review.json`, survive a re-analysis and go into the system prompt, where they take precedence over the script.

### M3 Chapter pipeline
- Chapters are created in order. A new chapter is only possible once all previous chapters are approved.
- Flow per chapter: chapter notes, scene plan (Claude suggests, the author edits), draft (streamed live), editing in the editor, rewriting with feedback, approval.
- Context for Claude: script, Story Bible, style guide and rules, summaries of all previous chapters, the end of the previous chapter verbatim, matching style examples from the library.
- After each draft, Claude suggests new characters, places and terms as Bible entries.
- Every version is saved (basis for M7).
- On approval: create a summary, confirm suggestions, store the chapter as a Markdown file.

### M3.1 Chapter planning ahead and review workflow
- Chapters can be planned ahead. Once the script is analysed (no open contradictions), the outline has entries, the Story Bible has confirmed entries and a timeline exists (from the script analysis or chapter time anchors), "Create chapters from the outline" creates a planned chapter for every outline entry without one (title and notes from the outline). The Chapters tab then lets Claude create the scene plans one chapter after another, with progress and a stop button.
- Status per chapter: `planned` (plan editable) -> `plan_approved` (plan fixed, chapter may be written) -> `review_pending` (text written or changed) -> `auto_checked` (automatic check ran on the current text) -> `approved` (human check done, chapter accepted and locked). Every new text version sets the status back to `review_pending`.
- Writing a chapter needs an approved plan and all previous chapters accepted. The plan can be reopened only while there is no text. Approval needs the automatic check first (`chapter.auto_check_missing`). Translation projects keep their old flow (no plan step, no check gate).
- Scene plans for later chapters use the plans of earlier chapters that are not written yet ("not written yet, only planned") instead of a summary.
- Logic errors: the whole-book continuity check stores its findings as problems per chapter (table `chapter_issues`); a new check replaces only the open ones. The chapter list and chapter view show each problem with explanation, passage and suggestion. "Fix error" lets Claude rewrite the chapter with the problem as feedback (streamed, stored as version `regenerated`); an accepted chapter is unlocked for this only once the new text exists and has to pass both checks again. "Intended" dismisses a problem.
- API: `GET/POST /api/projects/{slug}/chapters/planning`, `POST .../chapters/{n}/plan/approve`, `POST .../chapters/{n}/plan/reopen`, `GET .../chapters/issues`, `POST .../chapters/issues/{id}/dismiss`, `POST .../chapters/{n}/issues/{id}/fix` (SSE). `POST .../chapters/{n}/check` marks the automatic check as done.
- Migration: existing chapters with status `draft` become `review_pending`, so they need the automatic check before approval.

### M4 Per-chapter checks
- LanguageTool locally via Docker, names from the Story Bible as a project dictionary.
- Sentences over the maximum length, forbidden words, unknown or inconsistently spelled names.
- Results are highlighted directly in the text.

### M5 Whole-book check and export
- Logic and continuity across all chapters (contradictions, open plot threads, characters knowing things they shouldn't), style drift, repetitions.
- DOCX for Kindle Create: chapter titles as Heading 1, page break before every chapter, clean styles, front matter, no headers/footers, correct quotation marks per language.
- Checks before export: empty chapters, missing titles, open spelling errors.

### M6 Translation
- A translation project is derived from a finished German project.
- Glossary from the Story Bible: per entry, decide whether the name stays or is translated.
- Chapter-by-chapter translation, still approved per chapter, followed by English checks.

### M7 Learning from feedback
- Differences between the draft and the approved version, plus comments, are condensed into style rules.
- Rules apply across projects and can be confirmed and deleted in the UI.
- Approved passages become style examples.

### M8 Fine-tuning
- QLoRA on a 7-8B model on the RTX 3060, trained mainly on own and approved texts.
- Used as a local style reviser and style rater. Claude remains the main author.

### M9 Genre
- When creating a project, the genre is required: fantasy or science fiction. Older projects without a genre keep working but get a notice and no genre guidelines.
- Genre knowledge from research (docs/GENRES.md) is stored as approved default guidelines in `backend/app/genres/data/*.yaml`: subgenre tone, author guidelines, review criteria, Story Bible notes, language notes.
- Per project: subgenre, anglicism tolerance, info-dump threshold, deselect individual guidelines, add your own.
- Used in: guidelines in the system prompt, review criteria when rewriting and in the whole-book check, Bible notes during entity extraction, genre in style guide generation and translation.
- Style model: one adapter per language and genre, separate server port per genre (8020/8021). Learned rules optionally per genre.

### M9.1 Mixed genres
- Some books cannot be assigned to one genre, e.g. LitRPG mixes sci-fi (internet, smartphones, spaceships) with fantasy (mana, magic, swords, elves, dwarves). Like style templates, which can combine several sources, a project can now combine genres.
- A project keeps one required main genre and can additionally mix in other genres (`extra_genres`), each with its own optional subgenre (`genre_settings.extra_subgenres`).
- Guidelines, review criteria, Story Bible notes and language notes of all genres are combined; shared items (same ID) appear only once. The system prompt gets a "genre blend" note: rules that would exclude the other genre's elements only apply where the Story Bible does not establish them.
- Deselected guidelines of mixed-in genres are stored as `<genre>:<id>`. Removing a mixed-in genre drops its subgenre and deselections.
- The main genre alone decides the style model adapter and which corrections count for its training. Learned rules of all genres in the mix apply.

### M10 Context sync
- Learned rules, own texts (including approved chapters) and style templates are additionally stored in a private Git repository and kept in sync across all devices.
- Pull on start, upload via button. Merging happens in the database; per entry the newer change wins, deletions are transferred as tombstones.
- Style templates make a project's style profile reusable for new projects. Sources are resolved via sync ID or text fingerprint.

### M11 Book outline and plot threads
- Whole-book chapter outline: Claude proposes it from script, Story Bible, genre and target length (number of chapters, words per chapter). Already written chapters stay fixed as the first entries. The author edits, adds, deletes and reorders entries (title, goal, key events, point of view, notes) in the "Outline" tab.
- Plot threads with status (opened, developed, resolved) and per-chapter events. Setups (foreshadowing) with expected payoff, the chapter where they are planted and the planned payoff chapter.
- After each approved chapter, Claude records thread developments and payoffs and suggests new threads and setups as proposals (background task, failures never block approval). Re-approving a chapter replaces the automatic results for that chapter. Manual re-run: `POST /api/projects/{slug}/outline/track/{n}`.
- Generation context (scene plan and draft): the chapter's place in the outline ("chapter N of M", goal, key events, POV, the next two entries), open threads, open setups (marked due or overdue) and setups to plant in this chapter.
- Whole-book review: open threads and setups are listed in the report and passed to the continuity check. Export preflight warns about open threads and unpaid setups.
- Data lives in the project database (`outline_entries`, `outline_meta`, `plot_threads`, `setups`), created by `app/outline/store.py`. Translation projects have no outline.

### M12 Timeline and character state
- Every chapter gets an in-story time anchor (free text, so fantasy and sci-fi calendars work), a duration and key events.
- Per chapter and Story Bible entity, a state snapshot records what changed: location, condition (injuries etc.), knowledge and secrets, possessions, relationships, and magic/tech state. Empty fields mean "unchanged"; the state as of chapter N is the fold over all snapshots up to N.
- After each approval, Claude proposes timeline and state changes in the background. The author confirms, edits or deletes them in the new Timeline tab (re-proposing never overwrites confirmed entries).
- The state as of the previous chapter, the last time anchors and the author's time anchor for the new chapter are part of the chapter context for scene plan and draft.
- Per-chapter check against that state (knowledge, location, travel time, injuries, possessions, timeline), in the chapter view and the Timeline tab.
- Timeline tab: per-chapter view with the merged state at each chapter's end, and a per-entity view of all changes.
- Storage: tables `chapter_timeline` and `entity_states` in `project.db`, created by `backend/app/timeline/store.py`.

### M15 KDP listing texts
- New project tab "KDP texts": book description (KDP HTML), tagline, 7 keywords, 3 category suggestions, author bio draft, reading excerpt.
- Generated by Claude from Story Bible, chapter summaries, style guide and genre/subgenre; German projects for Amazon.de, English (translation) projects in US English for Amazon.com.
- Every field is editable, can be regenerated with feedback and copied; stored per project in `project.db` (table `marketing`).
- Checks against the researched KDP rules (description length incl. tags, allowed tags, keyword length, banned terms, contact data, emojis); rules and sources in `docs/kdp-marketing.md`.
- The excerpt is a verbatim passage from the first chapters chosen by Claude (by paragraph numbers, so the text is never rewritten).
- Optional: blurb as "About This Book" page in the front or back matter of the export; the bio can be taken over as "About the author".

### M16 Version diff and passage rewrite
- Diff between any two chapter versions (or the unsaved editor text) in the chapter editor, inline or side by side. Default: latest Claude version vs. current text.
- Prose diff instead of a line diff: sentences are aligned first, then changed sentences are compared word by word; a sentence group rewritten almost entirely is shown as one deletion plus one insertion (`backend/app/chapters/diff.py`).
- Passage rewrite: select a passage, optionally give an instruction, Claude rewrites only that passage (streamed). Context: same system prompt and chapter context as the pipeline, plus about 1500 words before and 600 words after the passage. Accept stores a new version of kind `passage` (instruction as feedback), reject stores nothing. Unsaved author edits are stored first as their own `edited` version.
- Learning (M7) and the fine-tuning dataset (M8) only learn from the author's own edits: the history since the last full draft is split at every passage rewrite, and only the edited segments in between are compared (`backend/app/chapters/history.py`). Passage instructions still count as feedback.

### M17 Editorial craft review
- Optional "Editorial" panel in the chapter view, triggered by the author before approval. Nothing runs automatically.
- Computed metrics (`backend/app/craft/metrics.py`, no model calls): dialogue share, sentence and paragraph length, scene breakdown (split at `* * *`), pacing over about ten equal slices of the chapter, estimated point of view per scene (first/third person, viewpoint character from the Story Bible), adverb and filter-word density, repetitions within 40 words and repeated sentence openings.
- Compared with the project's style profile (M2) and the average of the other chapters of the book. Deviations over 25 % are highlighted.
- Every conspicuous passage carries a text offset and is selected in the editor on click, like the M4 check markers.
- Claude's editorial comment (structured JSON): summary, per scene tension 1-10, pacing, goal, conflict and outcome, plus up to 12 findings (tension, show vs. tell, POV slips, pacing, scene goal, dialogue, genre criteria from M9). Each finding quotes a passage, which is anchored in the text tolerant of whitespace and quotation marks.
- The last review per chapter is stored in `craft/chapter-<n>.json` in the project folder and marked as outdated when the text changes.
- Findings can be copied individually or all at once into the "rewrite with feedback" field.
- API: `GET /api/projects/{slug}/chapters/{n}/craft` (metrics plus last review), `POST .../craft/review` (Claude).

## Open questions

Collect here what needs to be clarified before a milestone. Store planning results from other sessions as a separate file under `docs/` and link them here.

- M6 decided: US English, Claude suggests name translations (personal names stay), all chapters translated via the Batch API, approval per chapter.
- M5 decided: e-book only, heading "Chapter N" with title, scene breaks * * *, extra pages: imprint, acknowledgments, about the author.
- M9.1 decided: mixed genres as main genre plus mixed-in genres (not a list of equal genres), so the style model and fine-tuning data stay unambiguous.
- M9 decided: only fantasy and sci-fi as a required choice, one adapter per genre, learned rules optionally per genre, research content adopted in full (approved in chat, adjustable per project in the app).
- M10 decided: separate private repository (not the code repository), no Git LFS. Reference books, projects and model weights are not synced. Authentication via the device's Git login, no token in BookForge.
- M8 decided: style reviser and style rating, training in WSL2, BookForge shows the amount of text with a traffic light. Default base model in finetune/train.py, changeable via --base-model.

## Notes for parallel sessions

- Code is written sequentially, not in parallel, to avoid conflicts between PRs.
- Research and planning for independent topics (export, fine-tuning) can run in parallel. Submit results as a file under `docs/` via PR.
