# R16: Remove redundant backend tests, files m to z

- **Model:** Opus, high. Reason: deciding what still protects a behaviour.
- **Branch:** `claude/refactor-r16-tests-m-z` · **PR title:** `[R16] Remove redundant backend tests, files m to z` · **Label:** `release:none` · **PRs:** one
- **Depends on:** phase 3

## Goal and reason
24 test functions repeat what others check. The whole series removes at most 48 functions and 60 cases; this package at most 24 functions and 25 cases.

## Files
Only this package:
- `backend/tests/test_[m-z]*.py`

Shared with other packages (never at the same time):
- none

## Steps
1. Remove:

   | Remove | Still protected by |
   |---|---|
   | `test_print_pdf::test_spine_width_is_pages_times_kdp_paper_thickness` | `::test_kdp_constants_match_the_checked_help_pages`, `::test_print_info_with_pages_spine_and_warnings` |
   | `test_migrations::test_migrate_applies_only_pending_steps` | `test_migration_tracking::test_fresh_db_records_every_step`, `::test_old_db_records_legacy_steps_up_to_user_version` |
   | `test_migrations::test_load_migrations_in_number_order` | `test_migration_tracking::test_run_order_is_legacy_then_timestamps` |
   | `test_migration_tracking::test_timestamps_need_no_sequence` | the same test |
   | `test_outline_plan::test_old_databases_get_planned_thread_columns` | `test_migrations::test_legacy_project_db_upgrades` |
   | `test_variants_base::test_original_is_read_without_its_folder` | `test_variants_restore::test_notice_when_the_original_is_missing`, `test_variants_base::test_lists_show_books_only` |
   | `test_series::test_standalone_project_unchanged` | `test_series_volumes::test_remove_volume_and_delete_series`; the other checks are model defaults |

2. Merge (17 fewer functions): `test_projects` unknown project and path traversal (keep the `..%2F` case); `test_passage` single variant into `rewrite_streams_and_stores_nothing`, at most three variants into `variants_stream_in_parallel`; `test_retrain` no model folder with hand-trained adapter; `test_retrain_trigger` the five reasons not to start as one test with five cases; `test_sync` the two tests in which a rule travels; `test_marketing` empty overview with generate requires content; `test_story_matrix` both genitive tests by language; `test_script_review_chunks` short script into the split test; `test_variants_create` variant of a volume into `test_variants_series` (keep the check of `naming_rules`); `test_table` LookupError into get and 404; `test_translation` only translation projects with requires API key; `test_print_pdf` trim size into print info; `test_writing_insight` unknown chapter into context report.
3. Do not touch the cases in `test_variants_adopt_errors.py`; they protect against data loss.
4. For every removal and merge read both tests first. If the remaining test does not really cover the behaviour, keep the test and say so.
5. Move every check of a merged test into the target test. Do not merge if the target becomes hard to read.
6. Prove the protection for each removal that has a replacement: break the behaviour briefly and see the replacement fail. Do not commit that. List the results in the PR.

## Acceptance
- `cd backend && uv run pytest tests/test_[m-z]*.py -q -n auto`
- Functions and cases before and after (`--collect-only -q | tail -1`) in the PR, within the limit.
- `scripts/check` is green.

## Risks and way back
Risk: lost protection. Every removal is proven one by one. Way back: revert the PR.

## Start prompt
> You implement package R16 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R16-tests-m-z.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r16-tests-m-z` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
