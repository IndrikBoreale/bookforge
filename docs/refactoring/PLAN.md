# Refactoring plan

Goal: same behaviour for users, faster and fewer tests per change, less context to read, and pull requests that can be merged in parallel. Baseline: `main` at v1.16.0 (`e822090`), measured 2026-12-23.

The main session is the only one that edits files in `docs/refactoring/`. A sub-session reads its package file and [STANDARDS.md](STANDARDS.md), not this plan.

## 1. State and direction

The code is in good shape: no import cycles between modules, one function above complexity 15, one text conflict in the last 33 merges. So this is a small series: fix four data bugs, make tests and CI fast, remove the wait on `main`, then three targeted changes to the structure. No large rebuild.

Stays as it is: self-registering routers, tabs, pages and chapter panels; `Table`/`JsonDoc`; the `llm/` layer; hooks, job and estimator registries; timestamped migrations; one i18n file per feature; the 15 KB file limit; the short `CLAUDE.md` files.

## 2. Targets

| Goal | Measure | Baseline | Target | How measured |
|---|---|---|---|---|
| Test time, local | full backend suite | 89 s | 50 s or less | `uv run pytest -q -n auto`, median of 3 |
| | end-to-end suite | 205 s (two halves in a row) | 120 s or less | `scripts/check` step, median of 3 |
| Test time, CI | time to result per PR | 238 s | 170 s or less | median of 20 PR runs, `gh api .../jobs` |
| | backend test step (Linux) | 84 s | 60 s or less | same |
| | e2e job | 174 s | 120 s or less | same |
| Test amount, inventory | backend test functions / cases | 799 / 1003 | about 770 / 970 (at most 6 % removed, about 15 added) | `pytest --collect-only -q` |
| Test amount, per merge (CI) | CI runs per merge | 3.1 | 2.6 or less, of which 2.1 full | `gh run list`, 15 days |
| | runner minutes per merge | about 17 (estimate) | about 12 (estimate) | sum of job times |
| Test amount, per change (local) | affected files, already selected | mean 62 % of backend test time | decided after phase 2 (R17) | simulation over the last 60 PRs |
| Tokens | size of touched files per PR, median | 96 KB | 70 KB or less | same script, next 20 PRs that are not mechanical |
| | share of docs in it | 26 % | 17 % or less | same |
| Conflicts | PRs that had to merge `main` first | 16 of 60 | 0 for this reason | merge commits on PR branches |
| | text conflicts | 1 of 33 merges | no increase | replay with `git merge-tree` |

"Size of touched files" is an upper bound for reading, not measured tokens. Test coverage was not measured.

### Where the CI runs go

| Runs per merge | Today | After | Through |
|---|---|---|---|
| Pull request | 1.33 | about 1.06 | no forced update with `main` (ruleset, after R09) |
| Push to `main` | 1.0, cancelled by a quick next merge | 1.0, always complete | R09 |
| Release PR | 0.78, full (5.6 runner minutes) | 0.5 or less, light (about 1 minute) | R09: rebuilt only if version or changelog changes (a third of all PRs are `release:none`), version checks only |
| Total | 3.1 | about 2.6 | |

### Where the 96 KB come from

| Measure | Median per PR | Docs share |
|---|---|---|
| Today | 96 KB | 26 % |
| README no longer changed by feature PRs (R10); it is 29 KB and was touched by 23 of 60 PRs | 76 KB | 19 % |
| Guide and spec pages read by section, at most 6 KB each (rule in R10) | 73 KB | 16 % |
| i18n files read by key, at most 4 KB each (rule in R10) | 70 KB | 17 % |

Simulated on the last 60 PRs. R11 and R13 also shrink two often-read areas (`series/bible.py`, `ChapterView.tsx`); not included in the numbers.

## 3. Findings by priority

| # | Finding | Benefit | Effort | Risk | Package |
|---|---|---|---|---|---|
| 1 | Unsaved chapter text is lost after dismissing an issue or handling a Bible proposal (`ChapterView.tsx:62`) | very high | small | medium | R01, with a chapter key per project |
| 2 | Deleting a chapter leaves timeline, states and beta data behind (`chapters/store.py:334`) | high | small | low | R02 |
| 3 | Marketing generation overwrites edits made meanwhile (`marketing/service.py:332`) | high | small | low | R03 |
| 4 | Text saved during approval counts as approved (`generation/pipeline.py:254`) | high | small | medium | R04 |
| 5 | Backend tests: slow YAML parser, one app per test, disk sync; together 54 % of the time in a trial | high | small | low | R07 |
| 6 | End-to-end tests run one after another; both halves pass on their own | high | small | low | R08 |
| 7 | Required up-to-date branches make every merge outdate all other PRs | high | small | medium | R09 + ruleset |
| 8 | Without that rule `release.py` drops PRs merged between building and merging the release PR; releases are tagged before CI is green | high | medium | medium | R09 |
| 9 | README is the most-read file and a conflict hotspot although its feature list is generated | high | small | low | R10 |
| 10 | Which tables belong to a chapter or a Bible entry is listed by hand in at least five places | medium | medium | medium | R11 |
| 11 | `ChapterView` mixes loading, editing and display; `ChapterEditor` takes 28 props | medium | medium | medium | R13 |
| 12 | `costs/estimate.py` holds the estimators of four other features | medium | small | low | dropped, R14 keeps the rules only |
| 13 | Small frontend duplicates and dead API methods | low | small | low | dropped, issue #419 |
| 14 | 44 redundant test functions | low | small | medium | R15, R16 |

## 4. Target structure

No new layers. Two changes; the third planned one, moving the cost estimators to their features, was dropped on 2026-12-24:

| Area | Before | After |
|---|---|---|
| Per-chapter tables and entry IDs | lists in `variants/reset.py`, `variants/transfer.py`, `backup/series_ids.py`; delete hooks and remap functions of three features that nothing checks | `app/story_data.py` declares them once; tests compare it with the real schema and with what the hooks and functions do |
| Chapter editing state | in `ChapterView` | hook `useChapterDraft` |

Allowed direction: base (`errors`, `clock`, `config`, `db`, `table`, `jsonfile`, `text`, `prompts`, `hooks`, `busy`, `story_data`) → `llm`, `costs`, `jobs`, `projects` → features → `api`. An arrow means "may be imported by". Today's exceptions are listed in one test (R14). 26 packages depend on each other in a cycle, 36 when imports inside functions count; only the cost edges are removed, and the test stops new packages from joining the cycle.

### Three extensions, before and after

| Extension | Today | After |
|---|---|---|
| New per-chapter table that names Bible entries | migration, store, plus 5 places that nothing checks | migration, store, one entry in `story_data.py`; a test fails if it is missing or if a hook forgets the table |
| New feature tab | about 9 files including the README | about 8, no shared file except the guide index |

## 5. Test strategy

| When | What runs |
|---|---|
| While working | the one affected test file |
| Before a push | `scripts/check`: affected backend tests, frontend lint and build, end-to-end tests in two parallel halves |
| Pull request | jobs by path as today, all backend tests, end-to-end tests on two runners |
| Every push to `main` | everything, never cancelled |
| Release PR | version and docs checks, only while nothing but version, changelog and the generated README part differs; this is checked by content. Anything else: everything |
| Release, automatic or by hand | only from a commit on `main` whose full run is green |

- PRs run all backend tests. R17 (only affected tests) was dropped after the measurement, see section 9.
- Added: tests for the bugs, five safety tests (R06), two rule tests (R11, R14).
- Removed: at most 48 functions and 60 cases in the whole series. Every removal and its replacement is listed in R15 and R16.

## 6. Parallel pull requests

- At most 3 open PRs of this series, not counting the status PR.
- Independent packages branch from `main`. A dependent package waits for the merge; stacking is not needed here.
- Red `main`: no further merges until it is fixed or the causing PR is reverted. The main session checks `gh run list --branch main --workflow CI --limit 1` before it reports a PR as ready.
- Two PRs that only fail together are caught by the full run on `main`; no release can be made from that commit.
- No merge queue: GitHub offers it only for repositories owned by an organisation.

Settings only the owner changes:

| When | Setting |
|---|---|
| After the check that follows R09: dry run on `main`, two merges in quick succession, one complete release | ruleset `main-protection`: turn off "Require branches to be up to date before merging" |
| Keep | required checks `CI` and `Release label`; pull requests for collaborators only |

Hotspots that still hurt: README (R10) and the forced update (R09). `ROADMAP.md`, `de.json`/`en.json`, `main.py`, `api.ts` and `index.css` caused most past conflicts and are already split. Nothing else is touched for conflicts.

## 7. Phases and waves

| Phase | Wave | Packages (parallel) | Gate |
|---|---|---|---|
| 0 Plan | – | R00: this folder (main session) | owner merges; only then R01 starts |
| 1 Bugs and safety net | 1a | R01, R02, R03 | |
| | 1b | R04, R05, R06, R18, R19 | |
| | 1c, found during the phase | R20, R21, R22 | report, owner's OK |
| 2 Fast feedback | 2a | R07, R08; R23 right after R07 | |
| | 2b | R09, then its check after the merge, then R10 | ruleset, new measurements, decision on R17, owner's OK |
| 3 Structure (larger features pause) | 3 | R24, R11, R13; R14 as soon as a slot is free | R11 and R13 reviewed independently before the merge; report, owner's OK |
| 4 Fewer tests | 4 | R15, R16; merging end-to-end tests only if the owner approves the proposal made after R08 | final report; the last PR deletes `docs/refactoring/` |

Inside a wave no two packages share a file. A slot that becomes free is filled with the next package of the same phase if its files are free.

### Shared files, by package

| File | Packages, in order |
|---|---|
| `.github/workflows/ci.yml` | R08, R09, R24 |
| `.github/workflows/release.yml`, `docs/releasing.md`, `scripts/release.py` and its test | R09, R10 |
| `scripts/check.py` | R05, R08 |
| `CONTRIBUTING.md` | R05 |
| `backend/tests/test_chapter_delete.py` | R02, R21 |
| `backend/app/projects/store.py`, `backend/app/series/store.py` | R07, R23 |
| `frontend/src/components/ChapterView.tsx`, `chapterContext.ts` | R01, R22 (`chapterContext.ts` only), R13 |

## 8. Packages

| ID | Package | Goals | Model, effort | Depends on |
|---|---|---|---|---|
| [R01](packages/R01-editor-text-loss.md) | Keep unsaved chapter text | bug | Opus, high | R00 |
| [R02](packages/R02-chapter-delete.md) | Delete all data of a chapter | bug | Opus, high | R00 |
| [R03](packages/R03-marketing-overwrite.md) | Keep marketing edits made during generation | bug | Sonnet, medium | R00 |
| [R04](packages/R04-approval-race.md) | Never approve text that was not analysed | bug | Opus, high | R00 |
| [R05](packages/R05-external-pr-workflow.md) | Remove the dead external-PR workflow | bug, CI | Sonnet, medium | R00 |
| [R06](packages/R06-safety-net.md) | Safety net for restore, backup and start | safety | Opus, high | R00 |
| [R07](packages/R07-fast-backend-tests.md) | Faster backend tests | test time | Sonnet, medium | phase 1 |
| [R08](packages/R08-e2e-halves.md) | End-to-end tests in two halves | test time | Sonnet, medium | phase 1 |
| [R09](packages/R09-green-main-release.md) | Always test `main`, release only when green | conflicts, CI amount | Opus, high | R08 |
| [R10](packages/R10-readme-and-reading.md) | README features at release time, reading rules | tokens, conflicts | Sonnet, medium | R09 |
| [R11](packages/R11-story-data.md) | One declaration of chapter and entry data, checked by tests | structure | Opus, high | R02, R06, R19, R21, R23 |
| R12 | Frontend duplicates and dead code: dropped 2026-12-24, issue #419 | – | – | – |
| [R13](packages/R13-chapter-draft-hook.md) | Chapter editing state in one hook, moving only | structure, tokens | Opus, high | R01, R22 |
| [R14](packages/R14-import-rules.md) | Import rules and complexity limit | structure | Sonnet, medium | phase 2 |
| [R15](packages/R15-tests-a-l.md) | Fewer backend tests, files a to l | test amount | Opus, high | phase 3 |
| [R16](packages/R16-tests-m-z.md) | Fewer backend tests, files m to z | test amount | Opus, high | phase 3 |
| R17 | Affected backend tests per PR: dropped 2026-12-24, see section 9 | – | – | – |
| [R18](packages/R18-backup-prune-check.md) | Reproduce the loss of a safety backup (no PR) | bug | Sonnet, medium | R00 |
| [R19](packages/R19-keep-safety-backups.md) | Never delete safety backups automatically | bug | Opus, high | R18, before R11 |
| [R20](packages/R20-project-page-key.md) | Never carry form input from one project to another | bug | Opus, high | R01 |
| [R21](packages/R21-findings-of-deleted-chapter.md) | Remove findings of a deleted chapter | bug | Opus, high | R02, before R11 |
| [R22](packages/R22-keep-outer-whitespace.md) | Keep typed spaces at the end of the chapter text | bug, follow-up of R01 | Sonnet, medium | R01 |
| [R23](packages/R23-read-while-saving.md) | Read project files safely while they are saved | bug | Sonnet, medium | R07 |
| [R24](packages/R24-e2e-ci-wait.md) | Shorten the wait for end-to-end tests in CI | test time | Sonnet, medium | R08, R09 |

Haiku is not used: the search for broken links, stale names and commented-out code found nothing to fix.

## 9. Status

Between updates the state is on GitHub: `gh pr list --state all --search "[R in:title"`. Updated here once per phase, in one PR.

| Phase | State |
|---|---|
| 0 | done: R00 (PR #382) |
| 1 | done 2026-12-23: R01 to R06 and R18 to R22 finished, all PRs merged; v1.16.1 released with R01 to R04, R19 and R22 |
| 2 | done 2026-12-24: R07 (#407), R08 (#409), R23 (#410), R09 (#414), R10 (#417). Check of R09 passed: automatic run, dry run, two merges 85 s apart, release v1.16.3 |
| 3 | done 2026-12-24: R11 (#422), R13 (#421), R14 (#424), R24 (#420). The ruleset no longer requires up-to-date branches since 2026-12-24 02:15 |
| 4 | waits for the owner's OK; the smaller scope below is a proposal |

**Still open from phase 2:**
- The next newly opened release PR: do its checks start without "Approve and run"?
- The same PR: does the light check accept the README part that the release wrote (R10)?

### Measured after phase 1

Phase 1 only fixed bugs and added tests, so no value was meant to get better yet.

| Measure | Baseline | v1.16.0 measured again | After phase 1 | Target |
|---|---|---|---|---|
| Backend suite, local (median of 3, taken in turn) | 89 s | 68 s | 74 s | 50 s or less |
| End-to-end suite, local, one run after the other | 205 s | 186 s (1 run) | 216 s and 252 s (2 runs) | 120 s or less |
| Backend test step, CI | 84 s | 128 s | 155 s | 60 s or less |
| End-to-end job, CI | 174 s | 218 s | 239 s | 120 s or less |
| Time to result with end-to-end tests, CI | 238 s | 285 s | 320 s | 170 s or less |
| Runner minutes of such a run | 5.5 | 6.6 | 7.6 | – |
| Backend test functions / cases | 799 / 1003 | same | 832 / 1052 | about 770 / 970 |
| End-to-end tests | 47 | same | 64 | – |

- CI medians: 13 to 14 runs around v1.16.0, 9 to 10 runs after R22. Single runs of the same code differ a lot (backend step 105 to 179 s).
- **The CI baseline was too low.** It was the median of a day on which the suite grew from 756 to 1003 cases. Locally that growth doubled the backend time (34 s to 68 s on the same computer), so the rise comes from the tests, not only from the runners. The column "measured again" is the fair comparison for phase 2.
- **Test amount:** phase 1 added 33 functions, 49 cases and 17 end-to-end tests; the plan expected about 15 functions. With the approved limit for removals (48 functions, 60 cases) the series ends near 790 functions and 1000 cases, not 770 and 970. The owner accepted that.
- **Targets stay.** If R07 and R08 miss them narrowly, the values are reported and nothing more is added.
- **CI runs per merge:** 44 runs for 12 merges, 3.7 each. 6 of the 10 PRs of this phase had to merge `main` first. Both go down only with R09 and the ruleset.

### Measured after phase 2

| Measure | Baseline | v1.16.0 measured again | After phase 2 | Target |
|---|---|---|---|---|
| Backend suite, local (median of 3) | 89 s | 68 s | 51 s; `main` before R07 on the same evening 99 s | 50 s or less, missed by 1 s |
| End-to-end suite, local | 205 s | 186 s | 118 s with empty, 116 s with filled caches | 120 s or less, met |
| Backend test step, CI | 84 s | 128 s | 54 s | 60 s or less, met |
| End-to-end job, CI, slower half | 174 s | 218 s | 135 s | 120 s or less, missed |
| Time to result with end-to-end tests, CI | 238 s | 285 s | 199 s | 170 s or less, missed |
| Runner minutes of such a run | 5.5 | 6.6 | 6.2 | – |
| Backend test functions / cases | 799 / 1003 | same | 868 / 1111 | about 820 / 1050 at the end, accepted by the owner |
| End-to-end tests | 47 | same | 64 | – |
| CI runs per merge | 3.1 | – | later | 2.6 or less |
| Size of touched files per PR, median | 96 KB, 26 % docs | – | later; simulated 52 KB, 16 % docs | 70 KB or less, 17 % or less |
| PRs that had to merge `main` first | 16 of 60 | – | later | 0 for this reason |

- CI values: medians of 14 complete runs since R08. Phase 2 added 36 functions and 59 cases, mostly for the release rules; the file with 38 of the tests takes 9 s.
- **"Later"** means after about 20 normal PRs. The PRs since R09 are few, small and partly trials.
- The simulation applies the rules of R10 to the last 60 PRs, among them the small ones of this series. It is no measurement.

**Time to result in CI, 199 s:** waiting for runners 33 s, job `changes` 6 s, job `api` 24 s, setup of the end-to-end job 41 s (browser 21 s), tests of the slower half 89 s, `CI` 3 s (medians of each part).

Two simple measures, approved as R24: three instead of two parts in CI only (about 25 s less, nearly one runner minute more); a lighter browser installation (about 10 s less).

### R17: dropped

Simulated on 52 of the last 60 PRs with the current test times: 40 changed the backend, 16 of them need the whole suite anyway. The other 24 would run 26 % of the test time. That saves about 40 s of the backend job in those 24 PRs, but no waiting time as soon as end-to-end tests run, because these finish about a minute and a half later; a PR without them would be ready about 30 s sooner. Against it stands the risk that a PR turns `main` red. `scripts/check` selects the tests locally already.

### Phase 3 checked against the current code

| Package | Decision | Reason |
|---|---|---|
| R11 | keep, smaller | Six fixes in December come from this area (#361, #371, #380, #381, #387, #398). Keep the one declaration, the test against the schema, and a test that deletes a chapter and remaps an entry for every declared table. Drop the replacement of the features' own SQL: most of the risk, little of the benefit |
| R12 | drop | about 40 lines, no measurable benefit; collected in issue #419 |
| R13 | keep, only the first step | `ChapterView.tsx` has grown to 12.5 KB of 15 KB and is the most changed component; the move into a hook is needed before the next feature anyway. Drop the change of the 28 props: new behaviour risk for the author's text |
| R14 | keep, rules only | The estimators have not been touched since 2026-12-09, moving them pays nothing today. The import test and the complexity limit protect the structure |

### After phase 3

| Measure | Baseline | v1.16.0 measured again | After phase 3 | Target |
|---|---|---|---|---|
| Time to result with end-to-end tests, CI | 238 s | 285 s | 170 s (four runs, 165 to 187 s); `main` with two parts 208 s (eight runs) | 170 s or less, just met |
| Longest end-to-end job, CI | 174 s | 218 s | 112 s | 120 s or less, met |
| Runner minutes of such a run | 5.5 | 6.6 | 6.6 | – |
| Backend test functions / cases | 799 / 1003 | same | 877 / 1146 | about 820 / 1050 |

The other values did not change; what needs about 20 normal PRs still does.

- **R24:** the third part stays. The lighter browser saves about 5 s of download, which cannot be seen in the time to result. The parts are uneven (26, 17 and 21 tests), the first one sets the pace.
- **R11:** all 27 tables are classified. The tests found one place that is forgotten today: deleting a chapter leaves its plot threads and setups closed (#423). It is listed in `KNOWN_GAPS` of `backend/tests/test_story_data.py`; the test fails once it is fixed and still listed.
- **R13:** `ChapterView.tsx` went from 12.5 to 11.3 KB; the aim of 9 KB was dropped by the owner. **Loading the chapter stays in `ChapterView`:** inside the hook its effect would run before those of the word target, the rewrite cost and the draft context. A changed order of effects is changed behaviour, and the package was for moving only.
- **R14:** 12 exceptions in four files, 38 units in an import cycle. Both lists may only get shorter.

### Phase 4 checked against the current tests (proposal)

Since R07 the tests that R15 and R16 remove or merge cost about 14 of 363 s of computing time, spread over all cores. The reason left for them is less to read and to maintain.

| Part | Proposal | Reason |
|---|---|---|
| Browser clock in three end-to-end tests | do it, as R25 | estimate 20 to 25 s of 160 s of tests; `05-readers` lies in the slowest part |
| R15 and R16: remove 18 tests that others repeat | do it, as one package | clear cases, each with the test that still protects the behaviour |
| R15 and R16: merge 25 tests into others | drop | no measurable gain, but every merge has to be proven and reviewed |
| Merge five pairs of end-to-end tests | drop | 4 to 5 s; a failure is easier to read in small tests |

The series then ends near 860 functions instead of 820.

## 10. Rules for the series

Exceptions from the PR guidelines, approved by the owner for this series only:
1. Packages run in subagents started by the main session, not in app sessions. The main session starts the fix for a red CI run as a new subagent on the same branch.
2. Independent packages run in parallel from `main`.
3. The plan lives in `docs/refactoring/` and has a status, updated once per phase.
4. Titles are `[Rnn] <what changes>`, branches `claude/refactor-rnn-<name>`.

Everything else applies: English, `scripts/check` before every push, one `release:*` label, the PR template, issues for follow-ups, mechanical changes in their own PR or at least their own commit, only the owner merges.

No package starts before the owner has merged R00. Findings that matter for security go to the owner only, never into an issue, a PR or this folder.

Main session: coordinates, checks every diff and test result itself, keeps this folder up to date, never edits code, tests or workflows. It names model and effort for every start, uses a new subagent per package and no fork of itself. A package that fails on Sonnet is started once more on Opus with the first report. After that, or if it already ran on Opus, the owner decides. Deviations from the plan, incompatible changes and unclear test failures go to the owner at once; independent packages continue.

## 11. Protection against relapse

- Complexity limit 15 in ruff for `backend` (R14); today one function is above it.
- Import rules and package cycle as one test (R14).
- Schema against `story_data.py` as one test (R11).
- The 15 KB limit stays.
- Time budget: CI prints the 15 slowest tests today. Guide value 2 s per backend test; no failing check, because runner speed varies.

## 12. Changes to rules and docs

- `CLAUDE.md`: README features rule becomes shorter; new rule for reading docs and i18n by section (R10).
- `backend/CLAUDE.md`: per-chapter data goes into `story_data.py` (R11).
- `frontend/CLAUDE.md`: hook `useChapterDraft`, and the outdated sentence that `ChaptersTab` owns `busy` state (R13).
- `docs/releasing.md`: release only from a green commit (R09), README step (R10).
- `CONTRIBUTING.md`: how external PRs are prevented (R05).

## 13. Not recommended

- **Grouping `frontend/src/components` by feature:** moves about 146 files and four path rules for little gain; names already show the feature.
- **Resolving the whole package cycle:** 6 to 10 core files, no current problem.
- **One backend per Playwright worker:** needs a reseed per file; two halves reach the target.
- **Splitting `craft/metrics.compute`, `backup/unpack.restore` or `pipeline._stream_text`:** long, but linear and tested. The complexity rule keeps them from growing.
- **One name matcher for all features and one word count:** results differ on purpose or visibly for the user; that is a behaviour change, see section 14.
- **Removing the schema snapshot test (26 cases):** cheap and the only guard against accidental changes to Claude's answer format.
- **More test reduction:** would cost protection for backups and variants.

## 14. Separate lists

**Bugs:** 1 to 4 as R01 to R04, 5 as R05. Found during phase 1: R19 to R23.

**Data clean-up for bug 2:** decided: no clean-up and no migration.

**Confirmed in phase 1 (R18):** a backup made before a restore was removed by the tenth later backup. Fixed by R19.

**Filed as issues, not part of this series unless a package is named:**
- #384: a failed load looks empty in the beta panel and the dashboard.
- #385: unexpected errors in the book review and series recap are not logged.
- #388: delete single backups in the app.
- #395: a new project with the slug of a former one shares its backups.
- #396: lock the chapter text during an approval and the scene plan during its generation. After R13.
- #401: an auto-fix batch can store a proposal for a chapter deleted meanwhile.
- #408: adopting a plot variant should name the approval steps that still run.
- #411: write and read the remaining files safely (the rest of #402).
- #412: live tests probably cannot start while BookForge is running.
- #419: small frontend duplicates and unused code (from R12).
- #423: deleting a chapter leaves its plot threads and setups closed.

**Proposals for phase 4, not approved yet, in this order:**
1. Move the browser's clock forward (Playwright `page.clock`) in `05-readers`, `10-craft-batch` and `12-content-notes`, where the tests only wait for the next poll of the page. Estimate: 20 to 25 s of about 160 s. Not tried yet.
2. Merge five pairs of end-to-end tests with the same setup, 64 to 59 tests; every check stays a named step. In `20-unsaved-text`: dismissing an issue and rejecting a proposal; saving the title of a translation and translating again; another project and another chapter. In `21-project-change`: settings and style; saving keeps the form and changing the tab drops input. Estimate: 4 to 5 s. Tests about the order of loading and saving stay separate.

**Visible differences that need a decision, not part of this series:** two ways of counting words (`chapters/store.py:32` against `export/preflight.py:72`), and different rules for when a character counts as named.

**Breaks:** none for data, API, commands or settings. Two process changes, approved: the README on `main` shows the features of the last release (R10), and a release appears a few minutes after the merge, once CI is green (R09).

**Open risks:**
- The gain on Linux may be smaller than on Windows. R07 measures it before the PR is opened as ready.
- `workflow_run` cannot be tried before R09 is merged; the dry run, the manual release and the described way back cover the gap.
- After the ruleset change `main` can turn red. Users are not affected, since they get releases only.
- A PR merged between building and merging a release PR ships with that release but appears in the next changelog.
