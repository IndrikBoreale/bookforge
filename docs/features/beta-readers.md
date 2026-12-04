# Simulated beta readers

Spec for M21. Status and decisions: [ROADMAP](../ROADMAP.md).

## M21 Simulated beta readers
Several reader personas from the book's target audience read the book chapter by chapter and report the reading experience: where it gets boring, where they are confused, which characters do not work, whether twists land, whether the ending pays off, and where they would stop reading. Results come per chapter (an engagement curve per persona) and as an overall report. Findings are anchored to passages and can be handed to the M20 auto-fix.

This complements the technical checks and does not repeat them: M4 (spelling, typography), M5 (continuity, drift, repetitions), M17 (editorial craft per chapter) and M19 (quality gates). The prompts explicitly exclude spelling, style metrics, continuity checking and craft analysis. Personas report only what they experience as readers.

### Personas
- "Suggest readers" makes one `llm.complete_json` call (analysis model, effort `low`). It derives 3 personas (at most 5) from: genre, subgenre and mixed-in genres (M9/M9.1), the genre guidelines, and the KDP categories, keywords and blurb (M15, if present).
- Fields: name, short portrait, age group, reading habits, genre expectations, focus (plot, characters, worldbuilding, romance, action; several allowed), pet peeves and patience (`low`/`medium`/`high`; patience decides how early a persona would stop reading).
- The prompt asks for clearly different personas (e.g. an impatient genre binge reader, a casual reader, a critical worldbuilding fan), so they are not variants of one voice.
- The author can edit, add, delete and deactivate personas. Stored in `project.db`, table `beta_personas`.
- Personas speak the project language; English translation projects get English personas aimed at the US market.

### Reading flow (spoiler-free, parallel, Batch API)
Readers never see the Story Bible, the outline, scene plans or the approval summaries, because these contain author knowledge. They only know what a real reader knows: title, blurb, genre and what they have read so far.
- **Phase A, reader recap per chapter** (Batch API, parallel, effort `low`): what a reader knows after this chapter, about 120 to 200 words, without hidden intentions. Cached in `beta_recaps` by a hash of the chapter text and shared by all personas and later runs.
- **Phase B, reactions per chapter** (Batch API, parallel): one request per chapter for all active personas together. The prompt holds the recaps of chapters 1 to n-1 as compact reader memory and the full text of chapter n. Custom ID `ch-<n>`, so cost tracking (M13) books the call to the chapter.
- **Phase C, overall report** (one normal `complete_json` call, built in a background thread that holds the job claim, so the polls return at once; a failure ends the job as `failed` with `errors.report`): reads all reactions in reading order. The twist check is done here, after the fact: a persona's guess in chapter 3 is compared with the reveal in chapter 12. Phase B therefore needs no memory per persona and runs fully in parallel.
- The run is a job with polling, following the batch translation (`translation/batch.py`): `GET` on the job status advances A to B to C. Jobs live in `beta_jobs` and survive a restart. Only one job runs at a time (`beta.job_running`).
- Only approved chapters (`approved`) are read.

### Output per persona and chapter (phase B)
- `engagement` 1 to 10 and `would_continue` (`yes`/`hesitant`/`no`) with a reason; for `no`, the quote where the persona stops.
- An impression in the persona's voice (one or two sentences).
- At most 6 findings, each with a verbatim quote and a category: `boring`, `confusing`, `character`, `immersion_break`, `emotional`, `highlight` (positive, so feedback is not only about faults). Severity `low`/`medium`/`high`.
- Character reactions (`likes`/`indifferent`/`annoyed`, with a reason), guesses and open questions.
- Quotes are anchored in the chapter text with `craft.service.anchor` (offset and length).
- Stored in `beta_reactions` (chapter, persona, input hash, JSON).

### Overall report (phase C)
- Engagement curve: one line per persona over all chapters, with the stop points marked (SVG like the M17 pacing chart).
- Per persona: 1 to 5 stars, would recommend, would buy the next volume, stop point (if any) and a short review in the persona's voice.
- Twist check: per reveal, "predicted in chapter X", "surprising and fair" or "surprising but unprepared".
- Characters: who carries the book, who stays flat, who annoys, with consensus or dissent between personas.
- Ending: are expectations paid off, which open questions bother readers.
- Top 10 findings, ranked by the number of personas and severity, each with chapter and anchored quote.
- Stored as `beta_readers/report.json` in the project folder (written through a `.tmp` file and `replace()`).

### Hand-over to the M20 auto-fix
- "Add as issue" turns a finding into an open `chapter_issues` row with `source` `beta_reader`, its chapter, quote and explanation, and the fingerprint `beta:<chapter>:<normalized quote>`. Single findings or all non-positive findings of a chapter; `highlight` findings cannot be added.
- From there M20 handles it unchanged: locate (`autofix/locate.py`), propose (`autofix/propose.py`), accept/reject, "Propose all", verify (`autofix/verify.py`). A dismissed finding is not added again (same fingerprint). Whole-book reviews only replace `source = 'review'`, so added reader findings stay.
- Additions in M20, all additive: a source-specific task `task_beta_reader` in the propose prompt ("improve the reading experience without changing plot or facts"), a verify question `verify_task_beta_reader`, and a "Beta reader" badge in `IssueBadges`.
- Adding is manual on purpose: not every reader finding is an error, and adding them all would flood the fix queue with matters of taste.
- Accepting a fix in an approved chapter follows the M20 rule: the chapter goes back to `review_pending` and needs approval again.

### UI
- New project tab "Beta readers" (`BetaReadersTab`), after "Book" in `ProjectPage.tsx`: persona cards; start area with model (default `BOOKFORGE_MODEL_REVIEW`, Sonnet 5.5; Opus 5.5 or Haiku 5.5 selectable), scope (whole book, sample = first N chapters, only changed chapters) and cost estimate; progress per phase; engagement curve and report.
- Chapter view: a small "Beta readers" panel (`BetaChapterPanel`) with the chapter's findings, click to select the passage in the editor, and "Add as issue". Reactions are marked outdated when the chapter text changed since the run.
- A note in the UI says the results are a hypothesis about readers, not a replacement for real beta readers, and scores are comparable within one run only.
- Calls in `frontend/src/betaReadersApi.ts`, texts in `i18n/<lang>/betaReaders.json`, prompts in `prompts/<lang>/beta_readers.yaml`, errors as `beta.*`.

### Token efficiency
- All personas in one call per chapter: the chapter text is read once per run, not once per persona (about 75 % less input with 4 personas).
- Compact reader memory: about 150 tokens of recap per earlier chapter instead of the earlier text, so a chapter prompt stays around 8 to 12K tokens.
- Prompt cache: the system prompt (personas, blurb, genre, instructions) is the same in every call and carries the cache marker. In batches caching is best effort, so the estimate ignores it.
- Batch API (half price) for phases A and B; the run is not latency-sensitive.
- Model choice per run; phase A always uses effort `low`.
- Incremental re-runs: recaps are reused by chapter text hash, reactions by a hash of chapter text, earlier recaps and personas. A re-run only reads changed chapters; the report is one call. Scope "whole book" reads every approved chapter afresh (recaps are still reused), "only changed chapters" reuses every reaction whose input hash is unchanged.
- Sample run: the first N chapters (matches the Amazon "Look Inside" preview), or a free chapter selection.
- M13: estimate action `beta_readers` before the start (from the actual prompt sizes), budget confirmation like the other expensive actions. `batch_submit` checks the project budget.
- Rough estimate (90K words, 30 chapters, 4 personas, batch): about 0.5M input and 0.1M output tokens, so about 1 USD with Sonnet 5.5, 2 USD with Opus 5.5 and under 0.10 USD with Haiku 5.5.

### API (`/api/projects/{slug}/beta-readers`)
- `GET/POST personas`, `PUT/DELETE personas/{id}`, `POST personas/suggest`
- `GET estimate?scope=...&model=...`, `POST run` (start), `GET run` (job status, advances the phases), `GET report`
- `GET chapters/{n}` (reactions and findings of one chapter), `POST chapters/{n}/issues` (add findings as issues)

### Decisions
- Parallel mode only. A sequential mode with real memory per persona would be more faithful for boredom that builds up over chapters, but without the Batch API it costs about twice as much and is much slower. The report reconstructs that build-up from the curve.
- Only approved chapters are read.

### Risks
- Simulated readers tend to be too kind and too uniform. Countered by honest personas with pet peeves and patience, a required reason for every stop, and consensus weighting.
- Phase A recaps may still hint at author knowledge despite the instructions. Tests check that the prompt for chapter n contains nothing from later chapters, the Bible or approval summaries; recap quality is checked in practice.

## Code map
- Backend package `beta_readers/`: personas `personas.py`; run `jobs.py`; phases A/B `reading.py`, C `report.py`; `estimate.py`; chapter panel hand-over to the auto-fix `chapter.py`. Router `api/beta_readers.py`, prompts `beta_readers.yaml`, errors `beta.*`.
- Frontend: `betaReadersApi.ts`, `i18n/<lang>/betaReaders.json`; UI `BetaReadersTab`, `BetaPersonaCard`, `BetaPersonaForm`, `BetaRunPanel`, `BetaReportView`, `BetaEngagementChart`, chapter view `BetaChapterPanel`.
- Tests: `test_beta_readers`, `test_beta_reading`, `test_beta_chapter`.

## Slices
Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Spec | this file, ROADMAP row | – | claude/beta-readers-0-spec |
| 1 | Personas | migration `beta_personas`, `beta_readers/` package (models, store, `personas.py`), router (persona CRUD, `suggest`), prompts, `betaReadersApi.ts`, "Beta readers" tab with persona cards, i18n, errors, deviation row in the `CLAUDE.md` "Where code lives" table (`beta_readers` package, `betaReaders` frontend names), tests | 0 | claude/beta-readers-1-personas |
| 2 | Reading run and report | migration (`beta_recaps`, `beta_reactions`, `beta_jobs`), `reading.py` (phases A and B via Batch API, hashes, anchoring), `report.py` (phase C), estimate action `beta_readers`, run/report routes, engagement curve and report in the tab, tests (spoiler-free prompts, reuse on re-run, budget, full flow with fake batch) | 1 | claude/beta-readers-2-reading |
| 3 | Chapter panel and M20 hand-over | `BetaChapterPanel` in the chapter view, chapter route, "Add as issue" (`source` `beta_reader`, fingerprint), `task_beta_reader`/`verify_task_beta_reader` in the autofix prompts, badge, tests (add, locate, propose, verify, no re-add after dismissal, survives a new review) | 2 | claude/beta-readers-3-chapter-panel |
