# Writing insight (M25)

## Goal
Drafting a chapter is a black box today: the author clicks "Write", waits, and sees text appear. M25 shows what Claude receives and what the draft is doing while it runs:
- **Context inspector**: before a draft, the prompt is shown as named parts (script, Story Bible, summaries, end of the previous chapter, outline, timeline, style examples, task) with size, tokens and estimated cost. Per-chapter parts can be left out of a draft.
- **Live writing view**: while the draft streams, a stepper shows the phase (context, writing, extracting, saving), the scene being written is highlighted in the scene plan, and a counter shows tokens and cost.

## Decisions
- Only per-chapter parts can be excluded (`summaries`, `previous_end`, `outline`, `timeline`, `examples`). The system part stays complete so the prompt cache keeps working across calls for a chapter.
- Token counts use the same character-based estimate as the cost estimates (`costs/estimate.py` `tokens`). No API call.
- Translation projects have no writing context (`chapter.context_translation`).
- The current scene is detected from scene breaks in the streamed text (the export's `SCENE_BREAK_RE`, e.g. `* * *`); the scene list comes from the numbered or bulleted lines of the scene plan (otherwise every non-empty line).
- The live counter estimates tokens from characters; the real usage (all calls of the chapter since the draft started, including the Bible extraction) arrives as the `usage` event and is shown as a notice after the draft.

## API
- `GET /api/projects/{slug}/chapters/{n}/context` returns `ContextReport`: `sections[]` (`key`, `part` = `system`/`chapter`/`task`, `chars`, `tokens`, `preview` cut at 600 characters), `tokens` (sum of the parts actually sent) and `estimate` (the `draft` cost estimate). Query `exclude` (repeatable) marks per-chapter parts as `excluded`; each section also says whether it is `excludable`.
- Streamed draft, fix and expansion events (M25 slice 3, besides `text`, `status`, `done`, `error`): `phase` (`context`, `writing`, `saving`, `extracting`), `scene` (`index`, 0-based, sent when a scene break completes) and `usage` (`calls`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `cost_usd`) right before `done`.
- `POST .../chapters/{n}/draft` takes `exclude` (same keys) in its body; the excluded parts are left out of the chapter context of that draft only.

## Code map
- `backend/app/generation/context.py`: `system_sections` and `chapter_sections` return `(key, text)` pairs; `system_prompt` and `chapter_context` join them unchanged. System sections come stable first and the changing ones (`learned`, `bible`) last; `system_blocks` splits them there into two cache blocks. When a call has a cached prefix (draft, rewrite), `llm/client.py` sends the changing block after that prefix, so the Bible change of the entity extraction after a draft does not invalidate the cached chapter context.
- `backend/app/generation/insight.py`: `report(slug, number)`.
- `backend/app/generation/pipeline.py`: `_phase`, `SceneCounter` and the `usage` event in `_stream_text`; `costs/tracker.py` `usage_since`.
- Route in `backend/app/api/chapters.py`; tests `backend/tests/test_writing_insight.py`.
- Frontend: `components/ContextInspector.tsx` and `useDraftContext.ts`, shown in `ChapterEditor` before the first draft (the draft button asks first when the estimate exceeds the budget); `DraftProgress.tsx` and `useDraftProgress.ts` (state kept by `useChapterActions`) replace the plain live text while a draft streams; texts `i18n/{de,en}/writingInsight.json`, styles `styles/writingInsight.css`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Context sections | this spec, ROADMAP row; named sections in `context.py` (joined prompt unchanged), `GET .../context` with tokens, preview and draft estimate (~120 LoC) | – | claude/m25-1-context-sections |
| 2 | Inspector UI | `ContextInspector.tsx` (stacked bar, expandable list, cost), `DraftRequest.exclude`, draft cost hint for the first draft, i18n, README feature entry (~350 LoC) | 1 | claude/m25-2-context-inspector |
| 3 | Live phases | SSE events `phase`, `scene`, `usage` in `pipeline._stream_text`; `DraftProgress.tsx` with stepper, highlighted scene, live counter (~400 LoC) | 2 | claude/m25-3-live-phases |
