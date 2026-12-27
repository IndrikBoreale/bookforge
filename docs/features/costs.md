# Cost and token tracking

Spec for M13. Status and decisions: [roadmap](../roadmap/index.md).

## M13 Cost and token tracking
- Every Claude call (normal, streamed, batch) is recorded in `data/global.db` (`llm_usage`): model, input/output/cache-read/cache-write tokens, batch flag, cost in USD at the time of the call, project, chapter, action and what kind of call it was (section M32) (draft, rewrite, beats, entities, approval, review, translation, retranslation, glossary, style, ...). Recording happens in `app/llm/usage.py` (`report_usage`, re-exported by `llm/client.py`); a tracking failure never breaks the call itself.
- Attribution comes from the URL: an ASGI middleware (`app/costs/context.py`) derives project, chapter and action per request, so new features are tracked without code changes. Unknown routes use their last path segment as the action. Code can refine the action with `usage_context(action=...)` (used for draft vs. rewrite). Fake LLMs in tests report usage via `llm.report_usage(...)`.
- Price table per model in `app/costs/pricing.py` (Anthropic prices as of 2026-11, Opus 5.6 and Sonnet 5.6 as of 2026-12; cache writes 1.25x input with the 5-minute TTL and 2x input with the 1-hour TTL, model-specific cache reads, batch factor 0.5). A dated model ID (`-YYYYMMDD`) has the price of its base model; any other ID that is not in the table counts as unknown and gets the price of `FALLBACK_MODEL`, never that of a model whose name it only starts with. Editable on the global Costs page; overrides are stored in `data/pricing.json`.
- "Fetch current prices" on the Costs page (`POST /api/costs/pricing/refresh`, `app/costs/price_fetch.py`) parses the Markdown version of the official Anthropic pricing page (no Claude call), merges the prices (5-minute and 1-hour cache writes; retired models and Haiku 5.5's over-100K row skipped) and saves them. Errors: `costs.pricing_fetch_failed`, `costs.pricing_parse_failed`.
- Prompt cache: the stable book block (role, style, script, decisions, recap; first block of `system_blocks`) is cached for one hour (`MARKER_1H` in `app/llm/blocks.py`), in normal and batch calls. Authors read between drafts, so a 5-minute entry would expire and the script be written again; with one hour, working through drafts in one sitting writes the script once and then reads it at the cache-read price. The changing block (learned rules, Bible), the chapter-context prefix and single-text system prompts of one-off calls stay on the 5-minute TTL, because a 1-hour write costs 2x input and only pays off when reused. The project budget (`costs.budget_exceeded`) stays the guard against runaway costs.
- Cache layout: up to three system blocks keep their own marker (book block, Bible block, a feature's own instructions such as the outline's), so a feature's instructions never join the Bible block. With a cached prefix (`prefix=`), the blocks after the first move behind it (`blocks.split_changing`). Calls that read the chapter context send it as the prefix: draft, rewrite, autopilot draft, passage rewrite, scene plan, clarifying questions.
- Minimum cacheable length: the API ignores a marker on a prefix shorter than the model caches (512 tokens on the current models, more on older ones, `MIN_CACHE_TOKENS` in `app/llm/blocks.py`). `_request` drops such markers (`drop_short_markers`, estimated at 3.5 characters per token), so they never use up one of the four. `tests/test_cache_min_length.py` warns about call sites whose marked block is too short with the test book.
- Structured outputs and the cache: changing the answer schema (`output_config.format`) starts the cache over, so calls with different schemas never share a cached prefix. That is why the three calls after an approval became one call (see [chapters](chapters.md)) instead of sharing a cached chapter prefix.
- `max_tokens` is a ceiling, not billed: only generated tokens cost. Calls with short, bounded answers use a ceiling sized by their answer (summary and "story so far" recap 6,000, entities, timeline proposal and tracking 8,000, approval call 12,000, clarifying questions 6,000, all including low-effort thinking) instead of the 16,000 default, so a runaway answer stops early.
- Cache writes are split by TTL from `usage.cache_creation` (`ephemeral_5m_input_tokens` / `ephemeral_1h_input_tokens`; without the breakdown all writes count as 5-minute). `llm_usage` stores the total of cache writes and, since M32, the 1-hour part of it.
- UI: "Costs" tab per project (totals, by action, by model, per chapter, budget) and a global "Costs" page (all projects, price table). Every usage table shows the cache-hit rate per row: cache reads divided by all prompt tokens (input, cache reads, cache writes); "–" without prompt tokens.
- Estimates before rewrite/retranslation, whole-book review and batch translation (`GET /api/projects/{slug}/costs/estimate`), computed from the actual prompt size (characters / 3.5, plus an allowance for thinking tokens). Cache reads count only where the entry is alive for sure: a draft or rewrite reads the stable book block within an hour of the project's last call and the chapter context within five minutes of the chapter's last draft or rewrite (`_cached_input`, `tracker.last_call_at`); everything else stays on the safe (higher) side. `review_batch` estimates the whole-book review over the Batch API at half the price.
- Optional budget per project (`project_budgets` in `global.db`): warning from 80 %. Once used up, every further Claude call of that project is blocked (`costs.budget_exceeded`) until the author confirms it; `request()` in `api.ts` asks and repeats the request with the header `X-BookForge-Budget-Confirmed`. Actions whose estimate would exceed the budget also ask first.
- Streams aborted or failed mid-way have no final usage: input and cache tokens come from the message snapshot, output tokens are estimated from the text and thinking received so far (about four characters per token; a flat 4,000 tokens per thinking block whose text is omitted or redacted, the default display on current models). A call cancelled before Claude has begun to answer is booked by its first event, a moment after the cancel.

## M32 Lower Claude costs per book
Goal, basis and decisions: [m32](../roadmap/m32-ai-cost-optimization.md).

### Usage per call profile
- `llm_usage` also stores `profile`, `effort`, `duration_ms`, `stop_reason`, `cache_write_1h_tokens` and `prompt_chars` (length of the prompt text, to calibrate the characters-per-token estimate). All columns are nullable: rows from before M32 keep them empty, and older code ignores them. Every call has a profile, also streamed and batch calls; for a batch it is remembered when the batch is submitted (`llm_batch_calls`: per batch and custom ID, pruned after 30 days; `app/llm/batch_calls.py`), because results arrive later without it. A batch submitted before M32 is recorded with these columns empty.
- The profile name travels with model and effort in `**profiles.kwargs("<profile>")`; the client puts it into a context variable around the call (`running_call` in `app/llm/usage.py`), so `report_usage` finds it, also from a stream's own thread. It is never part of the request. `tests/test_llm_usage_profile.py` finds call sites without a profile.
- `duration_ms` is the time from the call to its last token; for a batch it is that of the whole batch. `profile` is the one asked for, also in the row of a second try on a stronger model.
- A stream that was aborted, or failed mid-way, is recorded with the stop reason `aborted`.

### Incomplete answers
- An answer that ends with `max_tokens` (or `model_context_window_exceeded`) raises `llm.too_long`, for every kind of call (`stop_error` in `app/llm/request.py`). It used to be returned as if complete by calls that do not stream, so a cut "story so far" recap could be stored and reach every later chapter.
- `schema_enforcement_failed` (Claude models after 5.5) counts as an invalid structured answer (`llm.invalid_json`), also in a batch result.
- Nothing asks again on its own after a cut answer; it would be cut again. A recap that is cut or empty is not stored: the summaries go out in full and the next approval tries again. A cut chapter summary stops the import of a book with its error; the chapter stays open and "resume" goes on there. A cut draft or passage ends the autopilot run as failed, with the chapter as the last complete version left it.
- `max_tokens` includes thinking, so the recap's ceiling is 6,000.

### Profile overrides
- `data/ai-profiles.json` may set model and effort per profile: `{"profiles": {"<profile>": {"role": "review", "model": "claude-...", "effort": "low"}}}`, every field optional. `role` is one of the configured models (`writer`, `analysis`, `review`, `fast`), `model` any model ID; with both, `model` wins. A model picked for the call itself (beta readers, autopilot settings) beats both. The file is read at every use, so a change needs no restart; code uses `profiles.overrides()` and `profiles.save_overrides()`. Like `data/pricing.json` it belongs to this computer: no project backup and no context sync takes it along.
- Without the file every profile behaves as declared in its `call_profiles.py`. An unreadable file or an unknown profile, model role or effort is ignored with a log line, never an error for the author; the other entries, and the other fields of the same entry, still apply. Estimates use the same resolution.
- An invalid structured answer (not parseable, `schema_enforcement_failed`) is asked again once on the next stronger role (`fast` to `review` to `analysis`), with the profile's effort. If the first try already ran on the model of the strongest role (`analysis`, or `writer`), there is no second call. A model that belongs to no role counts as the profile's role, and roles that share a model are skipped. Both calls are recorded, and the budget is checked before the second one. It applies to `complete_json` and `complete_model`; a batch result is not asked again. Refusals, `max_tokens`, budget and API errors never fall back this way.

### Quality comparison
`backend/evals/`, started only by hand (`uv run python -m evals run <suite>`), never part of `scripts/check` or CI. It prints the expected cost first, calls Claude only with `--confirm` and stops at a dollar limit. It uses the app's own prompt functions on a throwaway project in a temporary data folder. Cases in the repository are invented; the owner's own chapters stay in `data/evals/`, as do results, blind texts and their key.

| Stage | Suite | Cases and runs | Arms (first one: today) | Pass mark |
|---|---|---|---|---|
| 1 | `cache` | clarifying questions, scene plan, draft, passage in a row; 2 rounds | today's layout, new layout | from the second call on, cache reads cover at least 90 % of the book block |
| 1 | `json` | 10 clarifying questions, 10 scene plans without API schema | Opus 5.5 medium | at least 19 of 20 valid |
| 2 | `entities` | 12 German and 4 English chapters, 3 runs | Sonnet 5.5 low, Haiku 5.5 medium | recall at least 95 % and at most 2 points below today; false alarms at most 5 points above; no run below 90 % |
| 2 | `craft` | 12 chapters with 5 planted weaknesses each, 3 runs | Opus 5.5 medium, Sonnet 5.6 medium | recall at most 5 points below today; at most 10 % more false alarms |
| 2 | `timeline` | 12 chapters with 2 planted contradictions each, 4 clean ones, 3 runs | Opus 5.5 medium, Sonnet 5.6 medium | recall at most 5 points below today; at most 1 false alarm on the clean chapters |
| 2 | `approval` | 6 chapters with listed key facts, 3 runs | Sonnet 5.5 low, Sonnet 5.6 low, Opus 5.5 low | every critical fact in every run; at least 95 % of all facts |
| 3 | `passages` | 12 German passages, blind | Opus 5.5 high, Opus 5.5 medium, Opus 5.6 medium, Sonnet 5.6 medium | the owner rates at least 9 of 12 as good or better; no factual, name or joining error |
| 3 | `drafts` | 8 scenes of 1,000 words, blind | Opus 5.5 high, Opus 5.5 medium, Opus 5.6 medium | the owner rates at least 6 of 8 as good or better; no factual error |

Stage 2 runs over the Batch API. An optional judgement by Claude for stage 3 is extra information and never decides. The number of cases shows clear losses, not fine ones.

### Slices
A slice starts from `main` once everything in "Depends on" is merged. Rounds: 1 and 2; then 3, 4 and 5; then 6.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Foundation | this spec and the roadmap file; usage per call profile, incomplete answers, prices of the 5.6 models, profile overrides with one fallback on an invalid answer (~700 LoC) | – | claude/costs-1-foundation |
| 2 | Quality comparison | `backend/evals/` with all suites, blind view, cost limit and invented cases; sets model and effort itself (hardly any LoC in `app/`) | – | claude/costs-2-evals |
| 3 | Cache layout | chapter context of passages as cached prefix, variants start one after another, effort per message, no one-hour write for one-off calls, one fixed auto-fix schema; clarifying questions and scene plan without API schema so they share the draft's book block, with fallback and a switch (~500 LoC) | 1, 2; stage 1 before its merge | claude/costs-3-cache-layout |
| 4 | Batch and refusals | whole-book review as a batch by default; a refused part of a batch is asked once more as a direct call with server-side fallback, after a budget check (~250 LoC) | 1 | claude/costs-4-batch |
| 5 | Cost insight and control | costs per profile, projection to the end of the book, note on unusually expensive calls, estimate against actual cost, calibrated characters per token; model and effort per function as an advanced setting (~700 LoC) | 1 | claude/costs-5-insight |
| 6 | Switches and presets | every switch that passed its suite, the three presets, removal of the unused `rewrite_passage` profile (~300 LoC) | 3, 4, 5; stages 2 and 3 | claude/costs-6-presets |

In the second round slice 4 owns `app/llm/batch.py` and `app/book/`, slice 3 the rest of `app/llm/`, slice 5 `app/costs/` and the cost pages.

| # | Accepted when | Measured by | Way back |
|---|---|---|---|
| 1 | every normal, streamed and batch call has profile, effort, duration and stop reason; a cut recap is not stored; models are unchanged without overrides | no new row without a profile | revert; the extra columns do not disturb older code |
| 2 | a dry run shows costs without an API call; the dollar limit is tested; a deliberately bad answer fails | cost per stage against its estimate | delete the folder |
| 3 | tests compare the assembled prompt text; stage 1 passed, otherwise the switch stays off | one one-hour write per chapter instead of three; cache reads over 60 % of a passage's prompt; fallbacks under 5 % | the switch, else revert |
| 4 | a refused part is repeated exactly once, finished parts are kept | batch share of `book_review` | change the default back |
| 5 | the projection matches the recorded rows; a new model can be tried without a code change | mean estimate error under 25 % | delete the override |
| 6 | only profiles that passed are changed; "Best quality" equals the state before M32 | cost per chapter and profile before and after | override per profile, or "Best quality" |
