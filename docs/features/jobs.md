# Jobs and autopilot made visible (M27)

## Goal
Several long processes run in the background and report themselves only as a line of text: the autopilot, beta readers, translation, the auto-fix queue, style retraining, scene plans for many chapters, the whole-book review. M27 shows them as what they are:
- **Autopilot timeline**: the run as a row of nodes (draft or starting text, every round, how it ended) with each round's checks passed, own cost and duration; small charts per quality gate show the value over the rounds against its limit; clicking a round shows what it changed.
- **Unified job display**: one progress component (phases, bar, elapsed time, estimated time left, cancel) used by every long process, plus a job tray in the sidebar that lists what is running across projects.

## Decisions
- Charts are hand-written SVG like `CraftPacingChart`; no chart library.
- A round's own cost (`cost_delta_usd`) is the difference of the running total to the previous round (or to the draft cost before round 1). The running total `cost_usd` is updated after the round's rewrites, so the rewrite cost belongs to the round that made it.
- A round's diff goes from the version it checked (`version`) to the version its rewrites produced (`rewrite_version`); the last round usually has none.
- Old autopilot logs stay readable: the new fields have defaults.

## Code map
- Autopilot data: `Round.started_at`, `finished_at`, `cost_delta_usd`, `rewrite_version` and `AutopilotRun.draft_cost_usd` in `autopilot/models.py`; set in `autopilot/loop.py` through `state.close_round`; tests in `test_autopilot.py`.
- Autopilot UI: `AutopilotTimeline.tsx`, `AutopilotGateChart.tsx` and `AutopilotRoundDiff.tsx`, shown in `AutopilotPanel.tsx`; texts `autopilot.timeline.*`; styles in `styles/autopilot.css`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Split the autopilot panel | mechanical, no behaviour change | – | claude/m27-0-split-autopilot-panel |
| 1 | Autopilot timeline | this spec, ROADMAP row; round timing, own cost and rewrite version; timeline, gate charts and round diff (~450 LoC; the planned data and UI slices joined because the data slice alone was under 150 lines) | 0 | claude/m27-1-autopilot-timeline |
| 2 | Job registry | `jobs/` package, `GET /api/jobs` collecting autopilot, beta readers, translation, auto-fix, retraining, neutralizing and book import into one `Job` model with an ETA from earlier durations, cancel forwarded to the existing routes (~450 LoC) | 1 | claude/m27-2-job-registry |
| 3 | Job UI | `ui/JobProgress.tsx` and the sidebar `JobTray.tsx`; replaces the status lines in `BetaRunPanel`, `RetrainCard`, `TranslationTab`, `FixQueue` (~400 LoC) | 2 | claude/m27-3-job-ui |
| 4 | Server jobs | scene plans for many chapters and the whole-book review run as background threads with progress per chapter and appear in the registry (~450 LoC) | 3 | claude/m27-4-server-jobs |
