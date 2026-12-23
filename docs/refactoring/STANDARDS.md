# Standards for the refactoring series

`CLAUDE.md` and the side rules come first; this page adds only what the series needs.

## Code
- One pattern per task. Backend: `Table` and `JsonDoc` for storage, `complete_model` for Claude answers, `app/errors.py` for errors, `threads.spawn` for threads, `clock.now_iso` for timestamps. Frontend: `useApiData`, `useAction`, `useJob`, `useCrudList`.
- A feature registers itself. A central file never lists features if a registry exists.
- Base packages do not import features.
- A name used from another package has no leading underscore.
- Errors are reported with context. `except Exception` logs or re-raises.
- Comments explain why. No commented-out code.
- Guide values: files under 15 KB (checked), complexity up to 15 (checked from R14), functions up to about 60 lines. A longer linear function is fine; never split only for the number.
- An abstraction needs a problem that exists today, and at least two users.

## Tests
- Test what a user or caller can observe, at the cheapest level that finds the error: function, then API, then end-to-end.
- A bug fix starts with a test that fails for the right reason.
- No real waiting, no shared state between tests, any order.
- A removed test names the test that still protects the behaviour.

## Working rules for a sub-session
1. Read your package file and this page, then only the files you need, by section. Limit long output (`| tail -20`).
2. Start: `git fetch origin && git switch -c <branch from the package> origin/main`.
3. Change only the files named in the package. If another file is needed, stop and report.
4. While working run only the named tests. Moving code and changing it are separate commits.
5. Before the report: the package's acceptance commands, then `scripts/check`. The full suite runs in CI.
6. Open the PR (approved with the plan) with the title `[Rnn] <what changes>`, the PR template and the release label of the package. Never merge. Never edit `docs/refactoring/`.
7. After two failed attempts at the same problem, or for any deviation, doubt or unexpected test failure: stop and report.
8. Something that matters for security goes only into your report, never into an issue, a PR or a commit message.
9. Use test data only. Never open or change the real `data/` folder.
10. Report in at most 200 words: state (done, blocked, failed, deviation needed), changes, branch and PR, results with numbers, open points, effects on other packages.
