# Chapters: pipeline, version diff and passage rewrite

Specs for M3 and M16. Status and decisions: [ROADMAP](../ROADMAP.md).

## M3 Chapter pipeline
- Chapters are created in order. A new chapter is only possible once all previous chapters are approved.
- Flow per chapter: chapter notes, scene plan (Claude suggests, the author edits), draft (streamed live), editing in the editor, rewriting with feedback, approval.
- Context for Claude: script, Story Bible, style guide and rules, summaries of all previous chapters, the end of the previous chapter verbatim, matching style examples from the library.
- After each draft, Claude suggests new characters, places and terms as Bible entries.
- Every version is saved (basis for M7).
- On approval: create a summary, confirm suggestions, store the chapter as a Markdown file.

## M16 Version diff and passage rewrite
- Diff between any two chapter versions (or the unsaved editor text) in the chapter editor, inline or side by side. Default: latest Claude version vs. current text.
- Prose diff instead of a line diff: sentences are aligned first, then changed sentences are compared word by word; a sentence group rewritten almost entirely is shown as one deletion plus one insertion (`backend/app/chapters/diff.py`).
- Passage rewrite: select a passage, optionally give an instruction, Claude rewrites only that passage (streamed). Context: same system prompt and chapter context as the pipeline, plus about 1500 words before and 600 words after the passage. Accept stores a new version of kind `passage` (instruction as feedback), reject stores nothing. Unsaved author edits are stored first as their own `edited` version.
- Learning (M7) and the fine-tuning dataset (M8) only learn from the author's own edits: the history since the last full draft is split at every passage rewrite, and only the edited segments in between are compared (`backend/app/chapters/history.py`). Passage instructions still count as feedback.
