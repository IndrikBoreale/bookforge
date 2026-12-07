# Chapters: pipeline, planning workflow, version diff and passage rewrite

Specs for M3, M3.1 and M16. Status and decisions: [roadmap](../roadmap/index.md).

## M3 Chapter pipeline
- Chapters are written in order (since M3.1 they can be planned ahead, see below).
- Flow per chapter: chapter notes, scene plan (Claude suggests, the author edits), draft (streamed live), editing in the editor, rewriting with feedback, approval.
- Context for Claude: script, Story Bible, style guide and rules, summaries of all previous chapters, the end of the previous chapter verbatim, matching style examples from the library.
- After each draft, Claude suggests new characters, places and terms as Bible entries.
- Every version is saved (basis for M7).
- On approval: create a summary, confirm suggestions, store the chapter as a Markdown file.
- One Claude call on approval (`app/generation/approval.py`, profile `approval_analysis`): the summary, the timeline proposal (M12) and the plot tracking (M11) used to send the whole chapter three times. Features register their share (`ApprovalPart`: role sentence, context sections, task, answer model); the call sends the chapter first and once, then each part's context, then the tasks, and gets one structured answer with a field per part. The summary is stored right away. The other answers wait in memory for their approval hooks (`approval.take`, only for the same chapter text, once); a hook with no waiting answer (a part missing from the answer, a later run, another process) falls back to its own call with the old prompt. Hooks keep their order and failure isolation; translations skip all of it. Measured with the fake LLM on a 1,600-word chapter: 3 calls with about 8,900 input tokens became 1 call with about 3,500.

## M3.1 Chapter planning ahead and review workflow
- Chapters can be planned ahead. Once the script is analysed (no open contradictions), the outline has entries, the Story Bible has confirmed entries and a timeline exists (from the script analysis or chapter time anchors), "Create chapters from the outline" creates a planned chapter for every outline entry without one (title and notes from the outline). The Chapters tab then lets Claude create the scene plans one chapter after another, with progress and a stop button.
- Status per chapter: `planned` (plan editable) -> `plan_approved` (plan fixed, chapter may be written) -> `review_pending` (text written or changed) -> `auto_checked` (automatic check ran on the current text) -> `approved` (human check done, chapter accepted and locked). Every new text version sets the status back to `review_pending`.
- New chapters may be created (planned) at any time. Writing a chapter needs an approved plan and all previous chapters accepted. The plan can be reopened only while there is no text. Approval needs the automatic check first (`chapter.auto_check_missing`). Translation projects keep their old flow (no plan step, no check gate).
- Scene plans for later chapters use the plans of earlier chapters that are not written yet ("not written yet, only planned") instead of a summary.
- Logic errors: the whole-book continuity check stores its findings as problems per chapter (table `chapter_issues`); a new check replaces only the open ones. The chapter list and chapter view show each problem with explanation, passage and suggestion. "Fix error" lets Claude rewrite the chapter with the problem as feedback (streamed, stored as version `regenerated`); an accepted chapter is unlocked for this only once the new text exists and has to pass both checks again. "Intended" dismisses a problem.
- API: `GET/POST /api/projects/{slug}/chapters/planning`, `POST .../chapters/{n}/plan/approve`, `POST .../chapters/{n}/plan/reopen`, `GET .../chapters/issues`, `POST .../chapters/issues/{id}/dismiss`, `POST .../chapters/{n}/issues/{id}/fix` (SSE). `POST .../chapters/{n}/check` marks the automatic check as done.
- Migration step 6 of the project database: existing chapters with status `draft` become `review_pending` (they need the automatic check before approval) and the `chapter_issues` table is created.

## M16 Version diff and passage rewrite
- Diff between any two chapter versions (or the unsaved editor text) in the chapter editor, inline or side by side. Default: latest Claude version vs. current text.
- Prose diff instead of a line diff: sentences are aligned first, then changed sentences are compared word by word; a sentence group rewritten almost entirely is shown as one deletion plus one insertion (`backend/app/chapters/diff.py`).
- Passage rewrite: select a passage, optionally give an instruction, Claude rewrites only that passage (streamed). Context: same system prompt and chapter context as the pipeline, plus about 1500 words before and 600 words after the passage. Accept stores a new version of kind `passage` (instruction as feedback), reject stores nothing. Unsaved author edits are stored first as their own `edited` version.
- Learning (M7) and the fine-tuning dataset (M8) only learn from the author's own edits: the history since the last full draft is split at every passage rewrite, and only the edited segments in between are compared (`backend/app/chapters/history.py`). Passage instructions still count as feedback.
