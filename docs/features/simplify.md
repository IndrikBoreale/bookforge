# Simplify: less boilerplate per feature

Goal: the same features with less code to copy per feature, fewer central lists to edit and fewer always-loaded rule tokens. No user-visible change.

## Findings that drive the slices
- **Rules:** about 30 KB of `CLAUDE.md` files loaded per session, with several rules written four or five times. Slice 1 halves it.
- **Store layer:** no shared CRUD helper. There are 13 copies of get-or-404, 18 hand-built partial `UPDATE`s and about 22 one-line row mappers.
- **Claude calls:** `llm.complete_json` returns a raw dict although every caller has a Pydantic model. This leads to 33 `.get("x", [])` calls, hand-written type checks, and batch results parsed by hand in four places.
- **Background jobs:** five separate mechanisms and three copies of the thread `spawn`. `jobs/sources.py` (287 lines) is mostly adapters. A new job kind touches `JobKind`, the sources, the cost action map, the estimate `if`/`elif` chain and the labels, and these lists already drift: there are no cost labels for `autofix_propose`, `beta_readers`, `craft` or `marketing`.
- **Chapter delete:** `delete_chapter` leaves `chapter_questions`, `craft/chapter-N.json` and the autopilot log behind, so a new chapter with the same number inherits them.
- **Frontend:**
  - About 9 components copy the cost → start → poll → reload job cycle, with different status checks and poll intervals.
  - `OutlineThreadsCard`/`OutlineSetupsCard` and `BibleTab`/`SeriesBible` are near-duplicates.
  - The chapter view has 8 "save if dirty" variants with different guards and wires every panel by hand.
