# R15: Remove redundant backend tests, files a to l

- **Model:** Opus, high. Reason: deciding what still protects a behaviour.
- **Branch:** `claude/refactor-r15-tests-a-l` · **PR title:** `[R15] Remove redundant backend tests, files a to l` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 3

## Goal and reason
19 test functions repeat what others check. The whole series removes at most 48 functions and 60 cases; this package at most 20 functions and 35 cases.

## Files
Only this package:
- `backend/tests/test_[a-l]*.py`
- `backend/app/hooks.py` (`approval_hooks` only)

Shared with other packages (never at the same time):
- none

## Steps
1. Remove:

   | Remove | Still protected by |
   |---|---|
   | `test_hooks::test_features_register_their_approval_hooks`, then `approval_hooks` in `backend/app/hooks.py` | `test_learning::test_approval_learns_rule_and_builds_exemplars`, `test_approval_call::test_approval_sends_the_chapter_once_for_summary_timeline_and_tracking` |
   | `test_cache_min_length::test_warns_about_markers_below_the_minimum` | `::test_marker_on_a_short_prefix_is_dropped`; the warning needs no protection |
   | `test_cache_ttl::test_only_the_stable_book_block_is_cached_for_an_hour` (move the check for `["", "changing"]` first) | three tests in `test_cache_blocks` |
   | `test_jobs::test_empty` | `::test_log_of_a_deleted_chapter_is_skipped` |
   | `test_checks::test_heuristic_skips_common_nouns_close_to_a_name` | `::test_heuristic_rules_for_common_nouns`, `::test_without_languagetool_uses_name_heuristic` |
   | `test_beta_readers::test_suggest_without_api_key` | `test_chapters::test_without_api_key` |
   | `test_llm_typed::test_fake_llm_falls_back_to_the_offline_fake` | none needed, tests a test helper |
   | `test_llm_typed::test_fake_batch_answers_with_the_offline_fake` | `test_craft_batch::test_one_request_per_chapter_and_a_review_stored_for_each` |
   | `test_genre_files::test_fantasy_subgenres_span_main_and_part_file` | `test_genre_subgenres::test_subgenre_rules_follow_the_genre_items`, `test_genres::test_settings_validation_and_genre_switch` |
   | `test_approval_call::test_shared_schema_embeds_the_part_schemas` | `::test_approval_sends_the_chapter_once_for_summary_timeline_and_tracking` |
   | `test_fake_llm::test_prose_has_scene_breaks` | none needed, checks a constant of the fake |

2. Merge (8 fewer functions): the three `run_safely` tests in `test_llm_tasks`; the three `fit_targets` tests in `test_book_length`; in `test_autofix_queue` the prefix test into `test_propose_all_immediately_with_a_shared_prefix`; in `test_autopilot` `test_requires_scene_plan_and_original` with `test_draft_needs_approved_plan`; in `test_genres` `test_review_and_bible_sections` into `test_legacy_project_without_genre_still_loads`; in `test_craft_batch` `test_job_is_listed` into the test with one request per chapter.
3. `test_backup_glossary_ids.py`: the main test runs 12 combinations and the file takes 33 s of computing time. Use one set of IDs where order and archive age vary, if each kind of error is still caught by one case.
4. For every removal and merge read both tests first. If the remaining test does not really cover the behaviour, keep the test and say so.
5. Move every check of a merged test into the target test. Do not merge if the target becomes hard to read.
6. Prove the protection for each removal that has a replacement: break the behaviour briefly and see the replacement fail. Do not commit that. List the results in the PR.

## Acceptance
- `cd backend && uv run pytest tests/test_[a-l]*.py -q -n auto`
- Functions and cases before and after (`--collect-only -q | tail -1`) in the PR, within the limit.
- `scripts/check` is green.

## Risks and way back
Risk: lost protection. Every removal is proven one by one. Way back: revert the PR.

## Start prompt
> You implement package R15 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R15-tests-a-l.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r15-tests-a-l` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
