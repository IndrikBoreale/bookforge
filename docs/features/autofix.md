# Whole-book review auto-fix

Spec for M20. Status and decisions: [roadmap](../roadmap/index.md).

## M20 Whole-book review auto-fix
Builds on the M3.1 logic issues (`chapter_issues`). Today "Fix error" rewrites the whole chapter with the issue as feedback. M20 replaces that with targeted, located edit proposals. One finding may touch several chapters. The author sees each proposal as a diff and accepts or rejects it with one click. The whole-chapter rewrite stays as a fallback for findings that cannot be located.

### Sources of findings
- Continuity findings of the whole-book review (M5), stored as `chapter_issues` (M3.1).
- Open and overdue plot threads and setups (M11 `outline.plan_status`).
- Character state conflicts from the per-chapter state check (M12 `timeline.service.check`), via a "Propose fix" button in `StateCheckPanel`.
- Repeated phrases from the review (`book.review.repetitions`); their positions are known exactly, so they need no locating (#167).
- Each issue gets a `source` and a fingerprint (category, chapters, normalized quote), so a later review recognizes findings that were already fixed or rejected.

### Flow
1. **Locate** (`autofix/locate.py`), local first:
   - The review schema gets an optional `quotes: [{chapter, quote}]` field (one quote per chapter involved). Old reports stay valid.
   - Quotes are anchored with `craft.service.anchor` (tolerant of whitespace, quotation marks and shortened quotes).
   - Fallbacks (`autofix/locate_fallback.py`), per chapter in which no quote anchors: paragraphs naming a Story Bible entry (name or alias, whole words) that the quotes or the explanation mention; if exactly one paragraph does, it is the passage. Otherwise local embeddings (fastembed, `style/passages.py`) rank those paragraphs, or all paragraphs of the chapter, against the quotes and explanation. Without a shared name, paragraphs below a minimal similarity are dropped. The best paragraph wins if it leads the next one clearly. Scene breaks are never candidates.
   - Only if the result is still ambiguous (or the embedding model is unavailable): one Haiku call (`BOOKFORGE_MODEL_FAST`, effort `low`, usage action `autofix_locate`) that picks at most three of up to eight numbered paragraph excerpts (about 40 words each). Whether to replace a passage or insert after it is left to the proposal call, which returns `op` per edit anyway.
   - No candidate, or Haiku picks none: "cannot locate", the whole-chapter "Fix error" stays.
   - Threads and setups have no quote. Their candidate chapters are the payoff chapter, the chapters of the thread's events and the last written chapter; Haiku picks the insertion point.
2. **Propose** (`autofix/propose.py`): one call with the writer model per finding, covering all passages in all chapters involved, so the edits fit together.
   - Schema: `edits[{passage_id, op: replace|insert_after, replacement, rationale}]` plus `needs_author` with a question when the author must decide (e.g. which of two eye colours is right).
   - Proposals are stored in `issue_fixes` together with the base version of each chapter.
3. **Review**: per chapter a prose diff of the local excerpt (`chapters/diff.py`, M16). Actions:
   - Accept. All edits of a finding are applied atomically across chapters; single edits cannot be deselected (decided in TD-017). To drop one, edit its replacement or reject and propose again with an instruction.
   - Reject.
   - Propose again, with an optional instruction.
   - Edit the replacement text before accepting.
4. **Apply** (`autofix/apply.py`), under the chapter lock (`_Guard`), so it cannot collide with the pipeline or the autopilot (M19). If a chapter moved past the base version, the original text is re-anchored; if that fails, the proposal becomes `stale`.
5. **Verify**: after accepting, a short Haiku check of the changed passages (pattern of `autopilot.review.verify`): resolved, or a new contradiction? See "Verify and ignore (slice 5)".

### Versions, approval and learning
- New version kind `fix`. Like `autopilot`, it splits the history for learning (M7) and the fine-tuning dataset (M8) (`chapters/history.py` `PASSAGE_KINDS`). Its feedback is not learned as the author's feedback. It stays `fix` even if the author edited the replacement before accepting.
- Approved chapters follow the M3.1 rule `unlock_for_fix` (decided in TD-017).
  - The chapter goes back to `review_pending`; later chapters stay approved.
  - The free M4 check runs right after applying, so the chapter is `auto_checked` and the author re-approves it with one click.
  - Re-approval regenerates the summary, thread tracking (M11) and timeline proposals (M12) as usual.
- Translation projects are excluded. Translations of a changed chapter are not updated automatically.

### UI
- Proposal cards in `ChapterIssues` (chapter view).
- A "Fixes" queue on the page "Whole book" with "Propose all": cost estimate first, then immediately or as a batch.
- Status per finding: open, proposal ready, needs decision, accepted, rejected, stale.

### Propose all (slice 3)
- `GET autofix/queue` lists the open findings with the status of their latest proposal and whether they wait in a running batch. Candidates for "Propose all" are open findings without a proposal or with a stale one; rejected findings and findings with a pending proposal are left out.
- `POST autofix/propose-all`: below 5 candidates the proposals are made right away, one after another; a finding that cannot be located is reported with its error code and the others continue. A used-up budget stops the run (the author confirms and starts again; findings proposed so far are skipped then).
- From 5 candidates on, every finding is located right away (local, maybe one Haiku call per chapter) and the proposal calls go to the Batch API as `issue-<id>`. The located passages and base versions are stored with the job in `autofix_jobs`, so `GET autofix/job` can store the proposals when the batch has ended. Only one run at a time (`autofix.job_running`), also while it is being started. If the API has lost the batch, the job ends as `failed` with the code at each waiting finding; "Propose all" first asks for that batch and goes on with it if the API has it again, as for translations. A finding that was resolved, replaced by a later review or proposed on its own while the batch ran is `skipped`.
- All proposal calls of a run share the cached prefix from `propose.book_prefix` (full Story Bible plus all chapter summaries); the per-finding prompt then leaves out its own Bible entries and summaries. A single "Propose fix" keeps the compact prompt without prefix.
- Estimate action `autofix` (`autofix/estimate.py`): per candidate one writer call (batch price from 5 on) with system prompt, prefix and a typical passage context per chapter involved, plus, on the safe side, one Haiku locate call per chapter involved.
- UI: `FixQueue` on the page "Whole book" below the review, with the cost hint, the batch status (polled every 30 seconds) and links to the chapters, where the proposals are reviewed in `ChapterIssues`.
- Texts in `i18n/<lang>/autofix.json`, errors as `autofix.*`, calls in `src/autofixApi.ts`.

### More sources (slice 4)
- Every whole-book review syncs open plot threads and setups (M11) into `chapter_issues` after storing its findings (`autofix/sources.py` `sync_plan`): one open issue per thread or setup that is due, with `source` `thread` or `setup`, category `open_thread` or `open_setup` and the fingerprint `thread:<id>` or `setup:<id>`. Due means: a thread whose planned resolution chapter is written, an overdue setup, or any open thread or setup once every outline chapter is written. Issues no longer due are removed; dismissed ones are not created again.
- A new review replaces only open issues with `source = 'review'`; threads, setups and state conflicts stay.
- The issue's chapters are the candidate chapters (planned resolution or payoff, the thread's events or the planting chapter, the last written chapter), so the issue shows in those chapters. `autofix/locate_plan.py` ranks their paragraphs with local embeddings (without them: the last four paragraphs of each chapter), and one Haiku call picks at most two paragraphs across all candidates (usage action `autofix_locate`). The proposal prompt adds a source-specific task that prefers `insert_after`.
- State conflicts (M12): "Propose fix" in `StateCheckPanel` (chapter view) calls `POST autofix/state-conflicts/{number}`, which stores the conflict as an open issue with `source` `state` (reused by fingerprint), then proposes it; the proposal card appears below the conflict. Its quote anchors as usual.
- The queue items carry `source`; the UI labels non-review issues with a source badge (`IssueBadges`).
- Estimate: a thread or setup counts one passage and one locate call.

### Repeated phrases (#167)
- Every whole-book review also syncs its repeated phrases into `chapter_issues` (`autofix/repetitions.py` `sync_repetitions`): one open issue per reported phrase with `source` and category `repetition`, severity `low`, the phrase as quote, the chapters it occurs in and the fingerprint `repetition:<phrase>`. Phrases no longer reported are removed; dismissed ones are not created again. Translation projects are skipped.
- No locating step: `locate_repetition` finds the phrase's occurrences word by word, as the review counts them, in the current text of each chapter. The first occurrence in the book stays; every later one becomes a passage, the sentence around it (at most eight per proposal; the rest is reported again by the next review).
- The proposal prompt adds `task_repetition`: replace each passage with the same sentence in which only the phrase is reworded, with variants that differ from each other. The verification asks whether the phrase no longer repeats (`verify_task_repetition`).
- Accepting works as for every source: all edits together, `fix` versions, approval removed (M3.1 rule). The next review no longer reports the phrase, so its issue is gone.
- Repetitions are counted locally, so they stay out of the review's ignore list. Estimate: one proposal call with one passage per chapter involved, no locate call.

### Verify and ignore (slice 5)
- Accepting a fix ends with one Haiku call (`autofix/verify.py`, `BOOKFORGE_MODEL_FAST`, effort `low`, usage action `autofix_verify`). The prompt holds the finding and, per edit, the passage before and the passage after with about 400 characters around it. The question depends on the source: is the contradiction gone (review, state, verify), is the thread resolved (thread), is the setup paid off (setup). No cost estimate: it is one small call per accept.
- Result in `issue_fixes.verification` (JSON: `resolved`, `skipped`, `note`, `new_problems`, `new_issues`), shown on the accepted proposal card.
  - Not resolved: the issue is open again, so the author can propose again or fix it by hand.
  - New problems: at most three; each whose quote anchors in a changed chapter becomes an open issue with `source` `verify` and category `contradiction` in that chapter. The next review replaces them like its own findings.
  - If the call fails on accept, the fix stays accepted with `skipped` (`budget` or `error`) and `resolved` null; the check never undoes an accept (`verify_safely`).
  - Retry: `POST /api/projects/{slug}/autofix/fixes/{id}/verify` runs the check again for an accepted fix (others: `autofix.not_accepted`); it raises `costs.budget_exceeded` and `llm.*` like any call. The card shows "Verify again" while the verification is missing or skipped.
  - Fixed issues stay visible: `ChapterDetail.fixed_issues` lists the chapter's issues with status `fixed` whose fixed chapter is not approved again yet (the rule of `sources._awaiting_approval`); `ChapterIssues` shows them read-only with their accepted fix card.
- Ignore list: the next whole-book review gets the latest 30 dismissed findings (review, verify, state; with category, chapters, quote and explanation) as a prompt section and the instruction not to report them again (`autofix/ignore.py`). `issues.replace_from_review` also drops every finding whose fingerprint matches a dismissed one.
- A finding that is still open keeps its issue id across reviews (same fingerprint), so its proposals, including a rejected one, stay attached and "Propose all" does not propose it again.
- Threads and setups: tracking (M11) marks a thread resolved or a setup paid off only when the chapter is approved again. Until then `sync_plan` does not re-create a thread or setup issue that was fixed in a chapter that is not approved; after re-approval, a thread that tracking still sees as open comes back as a new issue.

### Deleted chapters (#390)
Deleting a chapter also deletes, with their proposals, the findings that name only this chapter and the open review findings (`review`, `verify`) with only one chapter left; every other finding that names it stays for its remaining chapters, open or closed, but loses its waiting proposals, and a running "Propose all" skips it. Its main quote, which does not say where it came from, goes if no remaining chapter contains it (found as auto-fix finds it, `craft.service.anchor`); a fixed finding keeps it as history and a repeated phrase is the finding itself. Review findings with two or more chapters left get the fingerprint of those chapters, so a dismissed one still counts for them but not for a chapter written again. Closed ones with one chapter left stay only as history: the fixed fingerprint `issues.OUTDATED` matches no new finding and keeps them off the ignore list.

A proposal, single or from a batch, is stored only if the finding is still open and names every chapter the proposal changes (`propose.require_current`), a batch one also only while the finding still waits in the job; check and insert share one transaction (#401).

### Token efficiency
- Locating is local in most cases. The review already pays for the per-chapter quotes, and the embeddings run locally. Haiku is only asked when the result is ambiguous.
- Compact proposal prompt instead of the whole chapter:
  - the paragraph plus about 150 words around each passage,
  - only the Bible entries that are mentioned,
  - summaries of the chapters involved,
  - the character state of the chapter.
  - Output is only the replacement texts.
- Prompt cache: system blocks (`context.system_blocks`) plus a book-wide prefix (Story Bible and chapter summaries) via `llm.complete(prefix=...)`. The prefix and the answer schema are the same for every finding of a run; an edit that names an unknown passage makes the answer invalid (`propose.known_passages`).
- Models: Haiku 5.5 for locating and verifying, the writer model only for replacement texts, effort `medium`.
- Batch API (half price) for "Propose all" from 5 findings on.
- M13:
  - Estimate action `autofix` before "Propose all".
  - Usage actions `autofix_locate`, `autofix_propose` and `autofix_verify`.
  - The project budget blocks calls as usual.
- Rejected or ignored findings are not proposed again.
- Rough estimate (not measured): about 0.05 to 0.08 USD per finding, against about 0.25 to 0.30 USD per chapter and finding for the M3.1 whole-chapter rewrite.

### Relation to M19 autopilot
- The autopilot works on one chapter before approval, in automatic rounds. M20 works on the whole book after the review, across chapters, and the author confirms every proposal. There is no loop.
- M20 reuses `anchor`, `llm.complete(prefix=...)`, the verify pattern, `chapters/diff.py` and the chapter lock. It does not change `autopilot/`.

### Decisions
Decided by the owner on 2026-12-04 (TD-017, #125):
- Approved chapters: a `fix` always removes the approval (M3.1 rule); the author re-approves with one click, which refreshes summary, tracking (M11) and timeline (M12). Fix edits never keep the approval.
- Multi-chapter findings: all or nothing. The edits of one finding are proposed to fit together, so dropping one could leave the book inconsistent.
- Repeated phrases become a source (#167); they need no locating. See "Repeated phrases (#167)".

## Code map
- Backend `autofix/`: sources (threads, setups, state conflicts) in `sources.py`, `locate_plan.py`; repeated phrases in `repetitions.py` (synced from `book/review.py` `run_review`); verification after accept `verify.py`; review ignore list `ignore.py`.
- UI: `IssueFixCard` in `ChapterIssues` and `StateCheckPanel`, `IssueBadges`, `FixQueue` in `BookTab`.
- Tests: `test_autofix`, `test_autofix_queue`, `test_autofix_sources`, `test_autofix_verify`; shared helpers in `tests/helpers/autofix.py`.
