# Book outline and plot threads

Spec for M11. Status and decisions: [ROADMAP](../ROADMAP.md).

## M11 Book outline and plot threads
- Whole-book chapter outline: Claude proposes it from script, Story Bible, genre and target length (number of chapters, words per chapter). Already written chapters stay fixed as the first entries. The author edits, adds, deletes and reorders entries (title, goal, key events, point of view, notes) in the "Outline" tab.
- Plot threads with status (opened, developed, resolved) and per-chapter events. Setups (foreshadowing) with expected payoff, the chapter where they are planted and the planned payoff chapter.
- After each approved chapter, Claude records thread developments and payoffs and suggests new threads and setups as proposals (background task, failures never block approval). Re-approving a chapter replaces the automatic results for that chapter. Manual re-run: `POST /api/projects/{slug}/outline/track/{n}`.
- Generation context (scene plan and draft): the chapter's place in the outline ("chapter N of M", goal, key events, POV, the next two entries), open threads, open setups (marked due or overdue) and setups to plant in this chapter.
- Whole-book review: open threads and setups are listed in the report and passed to the continuity check. Export preflight warns about open threads and unpaid setups.
- Data lives in the project database (`outline_entries`, `outline_meta`, `plot_threads`, `setups`), created by `app/outline/store.py`. Translation projects have no outline.
