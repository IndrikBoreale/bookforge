# Autopilot with a quality gate per chapter

Spec for M19. Status and decisions: [roadmap](../roadmap/index.md).

## M19 Autopilot
- Optional "Autopilot" panel in the chapter view. The autopilot runs the author's revision loop for one chapter: draft (only if there is no version yet), checks, review, targeted passage rewrites, check again. It stops when all quality gates pass, the maximum number of rounds is reached, the cost limit of the run or the project budget (M13) is used up, the rounds stop making progress, the author cancels, or the author changes the text meanwhile.
- **The autopilot never approves a chapter** and never confirms Bible suggestions. The author reviews the result (log, diff from start to end version) and approves as usual.
- Requires a scene plan (`autopilot.no_beats`), an editable original chapter (not a translation) and a ready script review. Follows the chapter workflow (M3.1): a first draft needs an approved plan and accepted previous chapters (`require_writable`). After a finished run the automatic check (M4) is recorded on the result (`auto_checked`), so the chapter waits for the author's own review and approval. Holds the same chapter lock as the pipeline, so drafting or a passage rewrite of the same chapter is blocked during the run; the editor and approval are disabled in the UI.

### Flow per round (`backend/app/autopilot/service.py`)
1. Free checks first: M4 checks (`checks.runner.check_text`) and, if reachable, the local style model's paragraph scores (M8). Typography hits with exactly one replacement are fixed by rule, without a model.
2. Claude: in the first round (and as an optional final check) one combined review call (`autopilot/review.py`) covers the editorial review (M17 categories), continuity with the recorded character state and timeline (M12) and the fit with outline, chapter notes, scene plan, threads and setups (M11). The chapter text is sent once. Findings quote a passage and are anchored in the text (`craft.service.anchor`).
3. Gates (`autopilot/gates.py`) compare the results with the thresholds. All passed: stop.
4. Repair plan: everything that fails a gate and has a position becomes a target; targets are grouped by paragraph, overlapping passages merged, at most 1500 words each, and the heaviest `max_passages` passages kept (fewer if the remaining cost limit does not cover them).
5. Each passage is rewritten with the M16 passage prompt (`generation.passage.rewrite_passage`, not streamed), the instruction built from its findings. Optionally, paragraphs that only fail the style score are revised by the local style model. All rewrites of a round become one new version of kind `autopilot`.
6. Next round: free checks again on the whole text; Claude only verifies the rewritten passages against their findings (cheap verification model). Findings outside the rewritten passages are carried over.
- Every round gets a penalty (weighted sum of findings and issues). If the rounds stop improving or the limit is reached and an earlier round was better, its text is restored as a new version. Findings without a quote (whole chapter) cannot be fixed by a passage rewrite and are listed as open notes for the author.

### Settings (`autopilot/settings.json` in the project folder)
| Setting | Default |
|---|---|
| Spelling/grammar (LanguageTool; skipped if not reachable) | at most 2 per 1000 words |
| Typography and forbidden words | 0 |
| Sentences too long | at most 3 |
| Editorial findings | 0 high, at most 2 medium |
| Continuity findings (high/medium) | 0 |
| Outline findings (high/medium) | 0 |
| Style model (skipped if not reachable) | at most 10 % of paragraphs below score 50 |
| Rounds / passages per round / cost limit per run | 3 / 4 / 2.00 USD |
| Reviewer model | `BOOKFORGE_MODEL_REVIEW` (default `claude-sonnet-5-5`) |
| Verification model | `BOOKFORGE_MODEL_FAST` (default `claude-haiku-5-5`) |
| Final full review | on |
| Local style model as reviser | off |

### Token efficiency
- Free local checks first; Claude only for what cannot be checked deterministically.
- One combined review instead of three separate calls; later rounds only verify the rewritten passages with a cheap model.
- Passage rewrites instead of full chapter rewrites, effort `medium`.
- The chapter context is sent as a second cached prefix of the user prompt (`llm.complete(prefix=...)`), so the passage rewrites of a round read it from the prompt cache.
- Hard caps: rounds, passages per round, cost limit per run (measured from `llm_usage`, actions `autopilot_draft`, `autopilot_review`, `autopilot_verify`, `autopilot_rewrite`), project budget. The run's limit is checked between the steps; the second try of an invalid answer (see [costs](costs.md)) checks only the project budget, so a run can exceed its limit by one call. The autopilot never confirms an exhausted budget.
- Estimate before the start (typical and maximum), computed from the actual prompt sizes.
- The Batch API is not used: every round depends on the previous one.

### Storage and learning
- Log of the last run: `autopilot/chapter-<n>.json` (status, step, stop reason, cost, per round the gates, findings, changes with before/after text and reasons, open notes). A run that was still `running` when the app restarted is shown as `interrupted`, in the panel and in the job list; this is written to the log the first time it is read, with `finished_at` set to that moment.
- Version kind `autopilot`: like `passage` it splits the history for learning (M7) and the fine-tuning dataset (M8), and its notes are not learned as the author's feedback.

### API
- `GET/PUT /api/projects/{slug}/autopilot/settings`
- `GET /api/projects/{slug}/chapters/{n}/autopilot` (last run), `GET .../autopilot/estimate`, `POST .../autopilot` (start, runs in the background), `POST .../autopilot/cancel`
