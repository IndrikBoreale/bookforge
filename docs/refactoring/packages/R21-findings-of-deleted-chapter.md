# R21: Remove findings of a deleted chapter

- **Model:** Opus, high. Reason: a delete path for user data with several dependent features.
- **Branch:** `claude/refactor-r21-deleted-chapter-findings` · **PR title:** `[R21] Remove findings of a deleted chapter` · **Label:** `release:patch` · **PRs:** one, closes #390
- **Depends on:** R02 merged. Approved 2026-12-23. Finished before R11.

## Goal and reason
Deleting a chapter leaves its findings (`chapter_issues`). They stay in the auto-fix queue and appear at a new chapter with the same number. A finding marked as fixed in the deleted chapter waits for its approval forever. Only the last chapter can be deleted, so the other chapters of a finding always come before it.

## Files
Only this package:
- `backend/app/chapters/issues.py`
- `backend/app/autofix/store.py`
- `backend/tests/test_deleted_chapter_findings.py` (new)
- `docs/features/relations.md`, `docs/features/autofix.md`

Shared with other packages (never at the same time):
- `backend/tests/test_chapter_delete.py` (R11)

## Rules (approved by the owner)
"Book review" means both sources in `REVIEW_SOURCES` (`review` and `verify`).

| Finding | What happens |
|---|---|
| Names only the deleted chapter, any status | deleted with its fix proposals |
| Names several, fixed or dismissed | stays as history without the deleted chapter; `fixed_chapter` is cleared if it was the deleted one |
| Open, two or more chapters remain | stays without the deleted chapter; quotes from it and waiting fix proposals are removed |
| Open, only one chapter remains, from the book review | deleted: the other side of the contradiction is gone |
| Open, only one chapter remains, other source | stays without the deleted chapter; waiting fix proposals are removed |

Fingerprints of findings from the book review:

| After the deletion | Open | Dismissed |
|---|---|---|
| Two or more chapters remain | computed again for the remaining chapters | the same; the entry stays in the list for the next review |
| One chapter remains | finding is deleted | marked as outdated |

- **Computed again** means with the function the review uses. The finding then stands for the remaining chapters only: it still matches the same problem there, but no longer a new one that includes the rewritten chapter.
- **Marked as outdated:** the entry stays as history but must no longer suppress anything. `replace_from_review` skips a new finding with the same category, chapters and quote as a dismissed one, and `dismissed_findings` hands such entries to Claude as "do not report again". Both must stop for marked entries.
- An empty fingerprint is no suitable mark, because it is already used: findings from before the column existed have it (`0007_autofix.py`, default `''`), and they belong in Claude's list. Never compute those again either. Use a fixed value, for example a constant `OUTDATED`, which no real fingerprint can equal, and leave it out in `dismissed_findings`. If you find something simpler that keeps the history and the old entries working, use it. Give the reason in the PR either way.
- **Other sources** (beta readers, repetitions, threads, setups, voices, editor, state) have their own formats: never change their fingerprint.

## Steps
1. Write the tests first and show that they fail: every row of the table, with a waiting fix proposal, an accepted one and a proposal that changes the deleted chapter. After creating the chapter again, the auto-fix queue, the open count of the chapter list and the chapter itself show nothing of the old findings. "Propose all" does not pick them up.
   - **Dismissed finding:** dismiss a finding of the book review about chapters 1 and 5 (one chapter remains), delete chapter 5, create it again and let the review report the same finding again. It must appear as open. Test it for `review` and for `verify`. The prompt of that review does not list the old entry.
   - A dismissed finding that never named the deleted chapter is still recognised and still listed, also an old one with an empty fingerprint.
   - **Dismissed finding with two chapters left:** dismiss a finding of the book review about chapters 1, 3 and 5, then delete chapter 5. The same finding about 1 and 3 is not created again, and the prompt of the next review lists the entry with chapters 1 and 3. After chapter 5 was created again, a finding about 1, 3 and 5 does appear as open.
   - The same when the finding was still open at the deletion and is dismissed only afterwards.
2. One `@on_chapter_deleted` hook in `autofix/store.py` that calls a function in `chapters/issues.py` and then cleans up the proposals, in one transaction. Two hooks would depend on their order.
3. Check a running "Propose all" job that still contains a deleted finding: collecting its results must not fail or bring the finding back.
4. Adapt the comparison test from R02: add findings that name only chapter 2, only chapter 1, and both, each with a proposal. Findings of chapter 1 and of the second project must be identical afterwards.
5. `docs/features/relations.md`: a confirmed relationship stays when the chapter it starts in is deleted, like a confirmed Bible entry. Add a check for it to the comparison test. `docs/features/autofix.md`: the rules above in two or three sentences.
6. No migration and no clean-up of existing data.

## Acceptance
- `cd backend && uv run pytest tests/test_deleted_chapter_findings.py tests/test_chapter_delete.py tests/test_autofix.py tests/test_autofix_queue.py tests/test_autofix_sources.py tests/test_book.py tests/test_book_review_batch.py tests/test_relations.py tests/test_docs.py -q -n auto`
- The report shows the failing run before the fix.
- `scripts/check` is green.

## Risks and way back
Risk: a finding that still matters is deleted. Only open findings of the book review with one remaining chapter are affected, and the next review replaces all of its open findings anyway. Way back: revert the PR; deleted rows only come back from a backup.

## Start prompt
> You implement package R21 of the BookForge refactoring in your own git worktree. Read `docs/refactoring/packages/R21-findings-of-deleted-chapter.md` and `docs/refactoring/STANDARDS.md` first and follow both, including the working rules. Do only this package on branch `claude/refactor-r21-deleted-chapter-findings` from the latest `origin/main`. Opening the PR is approved; merging is not. If you need a file that is not listed, if something is unclear or if two attempts fail, stop and report. End with the report described in STANDARDS.md.
