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

## Code map
- `frontend/src/components/editorMarks.ts` (locating findings), `EditorOverlay.tsx` (backdrop, strip, card position), `EditorMarkCard.tsx` (card and actions), wired in `ChapterEditor.tsx` with the check state from `useChapterCheck` and the fix/dismiss actions of the chapter view; styles `styles/editorInsight.css`, texts `i18n/{de,en}/editorInsight.json`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Marks in the text | this spec, ROADMAP row; backdrop with marks for check and whole-book findings, strip, card with actions (~400 LoC) | – | claude/m28-1-editor-overlay |
| 2 | Style deviation | `POST /style/paragraph-scores` (local metrics per paragraph against the style profile, 0–1 plus the two strongest reasons), shading in the strip, radar chart for the paragraph at the cursor (~400 LoC) | 1 | claude/m28-2-style-drift |
| 3 | Focus mode | full-screen editor, centred column, typewriter scrolling, quiet progress to the word target (~200 LoC; joins slice 2 if smaller than about 150) | 2 | claude/m28-3-focus-mode |
