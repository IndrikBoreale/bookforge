# Editor insight (M28)

## Goal
Findings live in lists next to the chapter text today: the check panel, the logic errors of the whole-book review, the craft review. The author reads a finding, clicks "show", and loses the list. M28 brings them into the text itself:
- **Marks in the text**: check findings and whole-book findings are underlined or tinted right in the editor; a narrow strip beside it shows where they are in the whole chapter. Putting the cursor into a mark opens a card with the explanation and the actions (replacement, ignore, add word, fix, intended).
- **Style deviation**: paragraphs are measured locally against the style profile and shaded in the strip; the paragraph at the cursor shows why.
- **Focus mode**: a full-screen writing column with a quiet progress to the chapter's word target (no streaks, no points).

## Decisions
- No editor library: a backdrop with exactly the textarea's box, font and wrapping holds the text with `<mark>` spans behind a transparent textarea; its scroll follows the textarea. The text the author edits stays a plain textarea.
- The card opens at the cursor (click or arrow keys), not on hover: the textarea is on top, so hovering cannot reach the marks, and the cursor also works from the keyboard. Escape closes it.
- Check findings are located again while the author types: at their offset, else their text within 400 characters of it, else they are hidden until the next check. Replacements are offered only while the check matches the text (otherwise the offsets would be wrong); ignore and add word always work.
- Whole-book findings are located by the quote for this chapter (or the main quote), exactly or by its first words.
- Overlapping marks keep the earlier one.
- Style deviation is local and free: the backend measures each paragraph (blank-line separated, lines without words such as scene breaks skipped) against the weighted metrics of the project's style sources (M2) on five axes, each 0 (as the profile) to 1 (far off):
  - sentence length: mean of the paragraph against the profile mean, fully off at a ratio of 2.5;
  - long sentences: share of sentences above the profile's 90 % value, beyond the expected 10 %;
  - paragraph length: words against the profile's mean paragraph, same ratio rule;
  - dialogue: dialogue share of the paragraph and two neighbours on each side against the profile share;
  - word choice: a forbidden word (fully off) or a content word repeated three or more times.
  Sentence and paragraph length are damped for paragraphs under 40 words (a one-line reply says little). The score is the mean of the two strongest axes; axes from 0.3 on become reasons. Without style sources nothing is shown.
- The editor sends its unsaved text 1.5 s after the last keystroke; a failed request keeps the last result quietly. Paragraphs from 0.3 on are shaded in the strip; the radar chart below the editor explains the paragraph at the cursor.
- Focus mode is a state of the chapter text card, not a route: the card covers the whole screen (sidebar, tabs and everything below the editor hidden), the text sits in a narrower centred column, and the line with the cursor is kept in the middle (typewriter scrolling, measured on the backdrop). Marks, strip and cards stay. The only chrome is a faded bar with the progress to the chapter's word target (the same count as the card header, no streaks, no points), save, and leave (also Escape; an open card closes first). Leaving keeps the text and the cursor.

## Code map
- `frontend/src/components/editorMarks.ts` (locating findings), `EditorOverlay.tsx` (backdrop, strip, card position), `EditorMarkCard.tsx` (card and actions), wired in `ChapterEditor.tsx` with the check state from `useChapterCheck` and the fix/dismiss actions of the chapter view; styles `styles/editorInsight.css`, texts `i18n/{de,en}/editorInsight.json`.
- Style deviation: `backend/app/style/drift.py` (`score_text`, `paragraph_scores`), route `POST /api/projects/{slug}/style/paragraph-scores` in `api/style.py`, tests `test_style_drift.py`; frontend `useStyleDrift.ts` (debounce), `StyleDriftPanel.tsx` (radar chart), shading in `EditorOverlay.tsx`.
- Focus mode: state and Escape handling in `ChapterEditor.tsx`, `FocusBar.tsx` (progress, save, leave), typewriter scrolling in `EditorOverlay.tsx` (`typewriter`, `caret`), styles under `.focus-mode` in `styles/editorInsight.css`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Marks in the text | this spec, ROADMAP row; backdrop with marks for check and whole-book findings, strip, card with actions (~400 LoC) | – | claude/m28-1-editor-overlay |
| 2 | Style deviation | `POST /style/paragraph-scores` (local metrics per paragraph against the style profile, 0–1 plus the two strongest reasons), shading in the strip, radar chart for the paragraph at the cursor (~400 LoC) | 1 | claude/m28-2-style-drift |
| 3 | Focus mode | full-screen editor, centred column, typewriter scrolling, quiet progress to the word target (~200 LoC; joins slice 2 if smaller than about 150) | 2 | claude/m28-3-focus-mode |
