# Cost and token tracking

Spec for M13. Status and decisions: [ROADMAP](../ROADMAP.md).

## M13 Cost and token tracking
- Every Claude call (normal, streamed, batch) is recorded in `data/global.db` (`llm_usage`): model, input/output/cache-read/cache-write tokens, batch flag, cost in USD at the time of the call, project, chapter and action (draft, rewrite, beats, entities, approval, review, translation, retranslation, glossary, style, ...). Recording happens in `app/llm/client.py` (`report_usage`); a tracking failure never breaks the call itself.
- Attribution comes from the URL: an ASGI middleware (`app/costs/tracker.py`) derives project, chapter and action per request, so new features are tracked without code changes. Unknown routes use their last path segment as the action. Code can refine the action with `usage_context(action=...)` (used for draft vs. rewrite). Fake LLMs in tests report usage via `llm.report_usage(...)`.
- Price table per model in `app/costs/pricing.py` (Anthropic prices as of 2026-11; cache writes 1.25x input, model-specific cache reads, batch factor 0.5). Dated model IDs fall back to their base model. Editable on the global Costs page; overrides are stored in `data/pricing.json`.
- "Fetch current prices" on the Costs page (`POST /api/costs/pricing/refresh`, `app/costs/price_fetch.py`) parses the Markdown version of the official Anthropic pricing page (no Claude call), merges the prices (5-minute cache writes; retired models and Haiku 5.5's over-100K row skipped) and saves them. Errors: `costs.pricing_fetch_failed`, `costs.pricing_parse_failed`.
- UI: "Costs" tab per project (totals, by action, by model, per chapter, budget) and a global "Costs" page (all projects, price table).
- Estimates before rewrite/retranslation, whole-book review and batch translation (`GET /api/projects/{slug}/costs/estimate`), computed from the actual prompt size (characters / 3.5, plus an allowance for thinking tokens, no cache savings, so on the safe side).
- Optional budget per project (`project_budgets` in `global.db`): warning from 80 %. Once used up, every further Claude call of that project is blocked (`costs.budget_exceeded`) until the author confirms it; `request()` in `api.ts` asks and repeats the request with the header `X-BookForge-Budget-Confirmed`. Actions whose estimate would exceed the budget also ask first.
- Not covered: streams aborted mid-way (no final usage), Haiku 5.5's higher price above 100K prompt tokens.
