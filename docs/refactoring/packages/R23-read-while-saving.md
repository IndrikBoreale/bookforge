# R23: Read project files safely while they are saved

- **Model:** Sonnet, medium. Reason: an existing helper is used in more places.
- **Branch:** `claude/refactor-r23-read-while-saving` · **PR title:** `[R23] Read project files safely while they are saved` · **Label:** `release:patch` · **PRs:** one, closes #400 and #402 (script files only)
- **Depends on:** R07 merged; starts right after it. Approved 2026-12-23.

## Goal and reason
On Windows a file cannot be opened for a moment while another thread replaces it. `read_text` in `backend/app/jsonfile.py` retries for that reason, but `project.yaml` (`backend/app/projects/store.py`, `_stored`) and `series.yaml` (`backend/app/series/store.py`) are read directly. A request, or a background job such as the one after a script upload, can then stop with `PermissionError`.

The same store writes script files directly into the target (`save_script_file`, issue #402). If that is interrupted, the author's text is incomplete or lost, also the previous version when a script is uploaded again.

## Files
Only this package:
- `backend/app/projects/store.py`, `backend/app/series/store.py`
- `backend/app/book_import/service.py`, only if the check in step 3 confirms it
- `backend/tests/test_jsonfile.py`, or a new test file if that one gets close to 15 KB

Shared with other packages (never at the same time):
- `backend/app/projects/store.py`, `backend/app/series/store.py` (R07 before; R11 changes `series/store.py` later)

## Steps
1. Write the test first. It must fail before the fix on Linux too, so do not depend on real file locks: let the first attempt to open `project.yaml` raise `PermissionError` and the second one succeed, below `jsonfile`, for example in `Path.open` or `Path.read_text`. Replace the pause of the retry, so the test does not wait. Check it through behaviour: loading the project (`GET /api/projects/{slug}`) works, and the same for a series.
2. Use `jsonfile.read_text` for both files, together with `load_yaml` from R07. No new helper and no change to the number of attempts or the pauses.
3. Search the backend for other files in a project or series folder that are read directly although the app can save them at the same time through `jsonfile` (atomic replace). Change only places with exactly this pattern. `book_import/service.py` (`PrefillSource`) is a candidate.
4. Report the rest and do not change it, with file, line and what could happen. Known places to look at: the other rows of #402, the hashes of a backup (`backup/pack.py`), `variants/transfer.py`, library texts, `sync/` and `retrain/`.
5. **Permanent errors stay errors:** a test in which the file can never be read shows that the `PermissionError` is raised after the last attempt, is not swallowed and does not appear as "project not found". A missing file is still reported at once, without retries. Check that listing all projects does not silently leave out a project that cannot be read, or report how it behaves today.

6. **Script files (#402), own commit, test first:** a script exists and is uploaded again; the write breaks off halfway. The old file must be complete and unchanged, and no temporary file may be left. The test must fail before the fix on Linux and Windows.
7. Write script files with `jsonfile.write_text` and read them with `jsonfile.read_text`. First check that the helper fits these files: encoding (UTF-8 without BOM), line ends on Windows and Linux, umlauts, an empty text. The bytes on disk must be the same as before. Also check that a leftover `.tmp` file appears neither in the list of scripts nor in a backup. If the helper does not fit, report it; do not change it and do not build a new one.
8. Only script files. Every other place named in #402 stays as it is; when the PR is open, say in its Follow-ups which rows remain, so that the main session can file them.

## Acceptance
- `cd backend && uv run pytest tests/test_jsonfile.py tests/test_projects.py tests/test_series.py tests/test_book_import.py tests/test_prefill.py -q -n auto`
- The report shows the failing run before the fix, and CI shows the new test green on Linux.
- The new tests take less than 0.5 s together.
- `scripts/check` is green.

## Risks and way back
Risk: a real permission problem is reported about one second later than today, after the last attempt. Way back: revert the PR.

## Start prompt
> You implement package R23 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R23-read-while-saving.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r23-read-while-saving` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
