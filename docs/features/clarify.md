# Clarifying questions and decisions (M26)

## Goal
Claude often guesses where the plan is silent, and the author then corrects the guess with a rewrite. M26 lets Claude ask first and turns open decisions into clicks:
- **Clarifying questions before a draft**: Claude reads the chapter plan against script, Story Bible, outline and earlier chapters and asks at most four questions with 2 to 4 answer options. Answers become part of the chapter context and can also be written into the Story Bible.
- **Decision cards**: whole-book findings come with 2 to 3 resolution options; choosing one (or writing an own decision) starts the existing fix stream with it as the instruction. Script contradictions already offer resolution options since M1 (`ScriptReviewPanel`), so they need no new card.
- **Variants side by side**: a passage rewrite can produce up to three variants in columns; the author takes one.

## Decisions
- Questions are an offer, never a gate: the draft works without them. The card sits right above the chapter text with a short explanation and the cost estimate, so it is offered before every first draft without an extra dialog at plan approval.
- Questions belong to planning: asking and answering are only possible while the chapter has no text (`clarify.has_text`). The plan lock does not apply, so questions also work after the plan is approved.
- A new round replaces the unanswered questions and keeps the answered ones; the chapter context already lists the answers, so Claude does not ask them again.
- Answers go into the chapter context as the part `clarifications` (after the scene plan; not excludable in the context inspector).
- Target `bible` writes the answer into the Story Bible as a **confirmed** entry: an existing entry (matched by name or alias) gets the answer appended to its description, otherwise a new entry is created with the type Claude named (default `term`). Proposed entries are avoided because the next draft replaces a chapter's proposed entries. A Bible answer cannot be changed afterwards (`clarify.answer_applied`); the author edits the Bible entry instead.
- Translation projects have no questions (`clarify.translation`).
- Cost action `clarify` (analysis model, cached book system prompt).
- Passage variants: `PassageRequest.variants` (1 to 3) starts that many streams in parallel threads; each variant gets its own approach in the prompt (close to the original, freer, bolder) so they really differ. Text events carry a `variant` index, `done` lists all `variants` (`text` stays the first, so single rewrites are unchanged). Nothing is stored; accepting one works like a single rewrite (version kind `passage`). The cost is about the number of variants times one rewrite; the UI says so.
- Decision cards: the whole-book review asks Claude for `options` per finding; at most three distinct ones are stored in `chapter_issues.options`. The chosen option replaces Claude's suggestion in the fix feedback (`issues.fix_feedback(..., choice)`). Findings from older reviews and other sources (threads, setups, state checks) have no options and keep the plain fix button.

## API
- `GET /api/projects/{slug}/chapters/{n}/questions`: the chapter's questions, answered and open.
- `POST .../questions`: Claude asks new questions (replaces the open ones).
- `PATCH .../questions/{id}`: `{answer, target: note|bible, entity_name?}`.
- `DELETE .../questions/{id}`: removes a question; a Bible entry it wrote stays.
- `GET /api/projects/{slug}/costs/estimate?action=clarify&chapter=n`.
- `POST /api/projects/{slug}/chapters/{n}/passage` takes `variants` (1 to 3).
- `POST /api/projects/{slug}/chapters/{n}/issues/{id}/fix` takes an optional body `{choice}`; `LogicIssue.options` lists the resolution options.

## Code map
- `backend/app/clarify/` (`models.py`, `store.py`, `service.py`), router `api/clarify.py`, prompts `prompts/{de,en}/clarify.yaml`, migration `project_db/202612041400_chapter_questions.py`, tests `test_clarify.py`.
- Context part in `generation/context.py` (`chapter_sections`), estimate in `costs/estimate.py`.
- Decision cards: `options` in `book/review.py` (`Finding`) and the review prompt in `prompts/{de,en}/generation.yaml`, column via `project_db/202612041600_issue_options.py`, stored in `chapters/issues.py`, `FixRequest` in `chapters/models.py`; UI `components/DecisionCard.tsx` in `ChapterIssues`; tests `test_decisions.py`.
- Passage variants: `stream_passage`, `_variant_prompt` and `_merge` in `generation/passage.py`, texts `passage.variant`/`approaches` in `prompts/{de,en}/generation.yaml`; UI variant count in `PassageRewrite.tsx`, columns in `PassageVariants.tsx`; tests in `test_passage.py`.
- Frontend: `clarifyApi.ts`, `components/ClarifyCard.tsx` (shown between the chapter plan and the chapter text while the chapter has no text) and `ClarifyQuestion.tsx`, styles `styles/clarify.css`, texts `i18n/{de,en}/clarify.json`. Saving or removing a question refreshes the context inspector through `draftContextChanged` in `useDraftContext.ts`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Questions backend | this spec, ROADMAP row; table `chapter_questions`, ask/answer/delete routes, Bible target, context part, cost action (~300 LoC) | – | claude/m26-1-clarify-backend |
| 2 | Questions UI | `ClarifyCard.tsx` above the chapter text: ask button with cost hint and loading placeholder, question cards with option chips, free text and note/Bible switch, answered questions folded; README entry (~300 LoC) | 1 | claude/m26-2-clarify-ui |
| 3 | Decision cards | resolution options for whole-book findings (column `options`), `DecisionCard.tsx` that starts the fix stream with the chosen option (~200 LoC) | 2 | claude/m26-3-decision-cards |
| 4 | Passage variants | passage rewrite with `variants: 1-3` (events carry a `variant` index), `PassageVariants.tsx` columns with differences to the original (~350 LoC) | 3 | claude/m26-4-passage-variants |
