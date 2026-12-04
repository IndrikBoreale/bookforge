# Book outline and plot threads

Spec for M11. Status and decisions: [ROADMAP](../ROADMAP.md).

## M11 Book outline and plot threads
- Whole-book chapter outline: Claude proposes it from script, Story Bible, genre and target length (number of chapters, words per chapter). Already written chapters stay fixed as the first entries. The author edits, adds, deletes and reorders entries (title, goal, key events, point of view, notes) in the "Outline" tab. Saving a reordered outline moves the chapter numbers of plot threads (planned chapters, events) and setups along with their entries; references to a deleted entry are cleared, and a planned resolve or payoff that would land before its opening or plant becomes flexible.
- Plot threads with status (opened, developed, resolved) and per-chapter events. Setups (foreshadowing) with expected payoff, the chapter where they are planted and the planned payoff chapter.
- Script first: the outline proposal gets the script analysis (summary, plot points, timeline, open questions) as explicit input and follows the script's plot and order, inventing only where the script leaves gaps. "Derive from the script" (`POST /api/projects/{slug}/outline/derive`) proposes plot threads and setups from the script and assigns them to the outline's chapters without changing the outline. It needs a script and the same script gate as the outline. Unconfirmed planning proposals are replaced; confirmed ones are passed as known and kept.
- Planned chapters are editable: threads have a planned opening and resolution chapter (`planned_open_chapter`, `planned_resolve_chapter`, project migration step 5), setups a planted and payoff chapter. All can be changed at any time in the Outline tab or left empty ("flexible": Claude places it where it fits). A resolution or payoff before the opening/planting is rejected (`outline.resolve_before_open`, `outline.payoff_before_planted`). In the chapter context, threads due for resolution are marked due/overdue, and threads planned to open in the chapter are listed separately.
- After each approved chapter, Claude records thread developments and payoffs and suggests new threads and setups as proposals (background task, failures never block approval). Re-approving a chapter replaces the automatic results for that chapter. Manual re-run: `POST /api/projects/{slug}/outline/track/{n}`.
- Generation context (scene plan and draft): the chapter's place in the outline ("chapter N of M", goal, key events, POV, the next two entries), open threads, open setups (marked due or overdue) and setups to plant in this chapter.
- Whole-book review: open threads and setups are listed in the report and passed to the continuity check. Export preflight warns about open threads and unpaid setups.
- Data lives in the project database (`outline_entries`, `outline_meta`, `plot_threads`, `setups`), created by the migrations in `app/projects/db.py`. Translation projects have no outline.

## Length limits and chapter word targets
- **Limits** (`project.length`, card "Length and requirements" in the outline tab): book words, words per chapter and number of chapters, each with an optional minimum and maximum, e.g. a publisher's 100,000-word minimum. Empty fields mean Claude decides; `style.chapter_words` stays the guide value.
- **Word target per chapter** (`outline_entries.target_words`): Claude proposes one per chapter when generating the outline (climaxes longer, transitions shorter). `outline/length.py` `fit_targets` then fills gaps with the guide value, clamps every target to the chapter limits and scales all targets so their sum meets the book limits. The author can edit each target in the outline editor; the editor shows the planned total and the limits it misses (`Outline.length`).
- **Drafts** use the chapter's own target (`context.target_words(project, number)`, also `GET /outline/target/{n}` for the chapter view).
- **Warnings, no blocking:** the whole-book review compares each chapter with its own target (`too_short`/`too_long`) and flags `below_min`/`above_max` against the chapter limits; the export preflight warns about the book and chapter limits and the Book tab shows progress towards the book minimum.
- **Expand chapter** (`POST /api/projects/{slug}/chapters/{n}/expand`, SSE like the draft): Claude lengthens a chapter below its target (raised to the chapter minimum) by deepening its scenes and adding beats from the outline and scene plan, keeping plot and style. The brief with current and target words is stored as the new version's feedback. Like a logic fix it unlocks an accepted chapter, which then needs both checks again; a chapter that already reaches its target is refused (`chapter.not_short`). Buttons: chapter view (below the target) and the Book tab's drift rows flagged `too_short`/`below_min` (opens the chapter view with `?expand=1`).

### Slices
Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Limits and planning | limits setting, per-chapter targets (migration), outline prompt, drafts, review and preflight warnings, UI (~550 LoC) | – | claude/book-length-1-limits |
| 2 | Expand short chapters | "Expand chapter" stream with a length brief, button in chapter view and Book tab (~200 LoC) | 1 | claude/book-length-2-expand |
