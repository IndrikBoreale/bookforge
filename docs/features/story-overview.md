# Story overview (M29)

## Goal
The structure of the book lives in text today: a scene plan is a numbered list, the threads and setups of the outline are lists, who appears where is only in the timeline. M29 makes that structure visible and movable while planning and writing:
- **Scene board**: the scene plan of a chapter as cards (point of view, place, time, characters, what happens) that can be reordered by drag and drop and edited in place.
- **Chapter briefing**: before writing a chapter, one card with what the author needs to know: how the previous chapter ended, which threads and setups are due, where the characters stand.
- **Story matrix**: chapters against characters and threads in one picture, with setups that never pay off marked.

## Decisions
- The scene plan stays the plain text field `beats` (no migration, no second source of truth). Claude returns the scenes as structured JSON, and the backend writes them in one canonical Markdown form:

  ```
  1. **Title**
     POV: Mara | Ort: Hafen | Zeit: Abend | Figuren: Mara, Jonas
     What happens, and the emotional core of the scene.
  ```

  Scenes are separated by a blank line. The labels are book content in the book's language (`prompts/<lang>/generation.yaml`, section `scenes`), and the frontend reads both languages. The draft prompt receives this text as before.
- The board parses the text and writes it back in the same form on every change. Plans in another form (hand-written, or older than M29) stay text, with a note that regenerating them gives cards. The author can switch to the text view at any time.
- The board only edits while the plan is open (status `planned`). After plan approval it is read-only, like the text field before.
- Saving stays with the chapter's save button: the board changes the plan like typing in the text field did.
- Drag and drop uses HTML5 drag events without a library. The edit form of a card also has earlier/later buttons, so reordering works from the keyboard.
- The edit form keeps its own state while typing, because the canonical text collapses spaces and drops empty character names.
- If Claude returns no usable scene, the call fails with `chapter.no_scenes` and the existing plan stays as it was.
- The chapter briefing is a pure aggregation (no Claude, no cost), computed on every load:
  - the summary and last 60 words of the previous chapter;
  - plot threads not yet resolved and setups not yet paid off whose planned chapter is this one (`due`) or earlier (`overdue`); proposals are left out;
  - the timeline states (M12) as the previous chapter left them, for the characters the chapter's title, notes or scene plan name by name or alias (all characters with a state if it names none, at most 8);
  - the last five activity events of this chapter.
- The briefing sits on top of the chapter view, open until the chapter has text and folded after; the author's choice is remembered for both phases. It reloads when the saved plan changes, so the named characters follow the scene board.
- The story matrix is also an aggregation without Claude, in the book plan tab, below the outline editor:
  - Characters: confirmed Bible characters, counted by name and alias (case-sensitive, whole words) in each chapter's current text. A green dot marks a timeline state in that chapter. Rows are sorted by total mentions, at most 30. The colour is scaled to the largest count of the whole matrix, so rows can be compared.
  - Threads: a line from the first recorded event (or the planned opening) to the resolution (recorded, else planned, else the last chapter while open). It is solid up to the last recorded event and dashed after.
  - Setups: from the planting to the payoff (made, else planned, else open to the end). A setup still planted although its planned payoff chapter is already written is overdue and drawn red. Dropped setups are faded.
  - Proposals of the outline are left out. Chapter numbers link into the chapter. The matrix reloads when the tab reloads its threads and setups.

## Code map
- Backend: `app/generation/scenes.py` (`Scene`, `render`, `generate`), called from `pipeline.generate_beats` (route `POST /chapters/{n}/beats` and the scene-plan job of M27). Prompt and labels in `prompts/{de,en}/generation.yaml` (`scenes`). Tests in `test_scenes.py`; the chapter fakes return scenes (`tests/helpers/chapters.py`).
- Briefing: `app/chapters/briefing.py` (`build`), route `GET /chapters/{n}/briefing` in `api/chapters.py`, tests `test_briefing.py`; UI `ChapterBriefing.tsx` on top of `ChapterView`, activity texts shared with the feed through `activityText.ts`.
- Story matrix: `app/outline/matrix.py` (`build`), route `GET /story-matrix` in `api/outline.py`, tests `test_story_matrix.py`; UI `StoryMatrix.tsx` in `OutlineTab`, lane geometry in `storyMatrixLanes.ts`.
- Frontend:
  - `components/sceneFormat.ts`: parses and renders the canonical form.
  - `SceneBoard.tsx`: cards, drag and drop, text view.
  - `SceneCard.tsx`: read view and edit form.
  - Used in `ChapterMeta.tsx`. `DraftProgress` shows the scene titles from it.
  - Styles in `styles/storyOverview.css`, texts in `i18n/{de,en}/storyOverview.json`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Scene board | this spec, ROADMAP row; structured scenes from Claude stored as canonical Markdown, scene board with drag and drop and inline editing (~450 LoC) | – | claude/m29-1-scene-board |
| 2 | Chapter briefing | `GET /chapters/{n}/briefing` (aggregation without Claude: end of the previous chapter, threads and setups due here, character states, recent activity), `ChapterBriefing.tsx` as a collapsible card on top of the chapter (~300 LoC) | 1 | claude/m29-2-chapter-briefing |
| 3 | Story matrix | `GET /projects/{slug}/story-matrix` (chapters × characters from timeline and name counts, threads with setups and payoffs per chapter), `StoryMatrix.tsx` in the outline tab with jumps into chapters (~500 LoC) | 2 | claude/m29-3-story-matrix |
