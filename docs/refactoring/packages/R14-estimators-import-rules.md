# R14: Move cost estimators to their features and add import rules

- **Model:** Sonnet, medium. Reason: follows an existing pattern; the rules are described exactly.
- **Branch:** `claude/refactor-r14-estimators-import-rules` · **PR title:** `[R14] Move cost estimators to their features and add import rules` · **Label:** `release:none` · **PRs:** one
- **Depends on:** R04, R06

## Goal and reason
`backend/app/costs/estimate.py` contains the estimators for review, translation, rewrite, draft and clarify and imports their features inside functions. Autofix, beta readers, content notes and craft already register their own. After the move nothing in `costs` imports a feature except `chapters`. A test and a complexity limit keep the structure from getting worse.

## Files
Only this package:
- `backend/app/costs/estimate.py`
- new: `backend/app/{book,translation,generation,clarify}/estimate.py`
- `backend/app/api/{book,translation,clarify}.py` (import that registers)
- `backend/tests/test_import_rules.py` (new)
- `backend/pyproject.toml`
- `backend/app/craft/metrics.py` (one comment)
- `backend/app/main.py`, `backend/app/generation/passage.py` (threads)
- `backend/app/beta_readers/store.py`, `backend/app/content_notes/rating.py` (dead code)

Shared with other packages (never at the same time):
- `backend/app/api/chapters.py` (import that registers; R04)

## Steps
1. First commit, moving only: move each estimator to its feature and register it there. Shared numbers and helpers stay in `costs/estimate.py`. The list of action names stays, because the API type depends on it.
2. `test_import_rules.py`, first rule: base packages (`errors`, `clock`, `config`, `db`, `table`, `jsonfile`, `text`, `prompts`, `hooks`, `busy`, `story_data`, `llm`, `costs`, `jobs`, `projects`) import no features. List today's exceptions with a reason. An exception that is no longer needed must fail too.
3. Second rule: the packages that depend on each other in a cycle, counting imports inside functions, are a subset of a fixed list. The list may only get shorter. Read the code with `ast`, without a new dependency; aim for 80 lines or fewer.
4. Ruff: add `C901` with `max-complexity = 15`. Only `compute` in `craft/metrics.py` is above it; allow it there with a reason.
5. Start the two raw threads in `main.py` and `generation/passage.py` through `threads.spawn`. If that changes behaviour or test control, leave it and report.
6. Remove `get_persona` in `beta_readers/store.py` and `AGES` in `content_notes/rating.py` if a search confirms that nothing uses them.

## Acceptance
- `cd backend && uv run ruff check . && uv run pytest tests/test_import_rules.py tests/test_costs.py tests/test_jobs_registry.py tests/test_book.py tests/test_clarify.py tests/test_translation.py tests/test_writing_insight.py tests/test_passage.py -q -n auto`
- A trial import of a feature in `app/table.py` makes the test fail.
- `scripts/check` is green.

## Risks and way back
Risk: an estimator is not registered because its module is not loaded; `test_jobs_registry.py` checks that. If R11 is merged first, `story_data` is already a base package. Way back: revert the PR.

## Start prompt
> You implement package R14 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R14-estimators-import-rules.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r14-estimators-import-rules` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
