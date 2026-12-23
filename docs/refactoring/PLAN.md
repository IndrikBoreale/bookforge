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
| 12 | `costs/estimate.py` holds the estimators of four other features | medium | small | low | R14 |
| 13 | Small frontend duplicates and dead API methods | low | small | low | R12 |
| 14 | 44 redundant test functions | low | small | medium | R15, R16 |

## 4. Target structure

No new layers. Three changes:

| Area | Before | After |
|---|---|---|
| Per-chapter tables and entry IDs | lists in `variants/reset.py`, `variants/transfer.py`, `backup/series_ids.py`, delete hooks and remap functions of three features | `app/story_data.py` declares them once; a test compares it with the real schema |
| Cost estimators | `costs/estimate.py` imports book, translation, generation, clarify | each feature registers its own, as autofix, craft and beta readers already do |
| Chapter editing state | in `ChapterView` | hook `useChapterDraft`; editor reads the existing `ChapterContext` |

Allowed direction: base (`errors`, `clock`, `config`, `db`, `table`, `jsonfile`, `text`, `prompts`, `hooks`, `busy`, `story_data`) → `llm`, `costs`, `jobs`, `projects` → features → `api`. An arrow means "may be imported by". Today's exceptions are listed in one test (R14). 26 packages depend on each other in a cycle, 36 when imports inside functions count; only the cost edges are removed, and the test stops new packages from joining the cycle.

### Three extensions, before and after

| Extension | Today | After |
|---|---|---|
| New per-chapter table that names Bible entries | migration, store, plus 5 lists that nothing checks | migration, store, one line in `story_data.py`; the test fails if it is missing |
| New cost estimate for an existing feature | feature and `costs/estimate.py` with function and import | feature; only the action name in `costs/estimate.py` |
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

- PRs keep running all backend tests until phase 2 is measured. Then R17 is decided. Expectation: little gain, because the end-to-end job, not the backend, sets the waiting time.
- Added: tests for bugs 1 to 4, five safety tests (R06), two rule tests (R11, R14).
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
| | 1b | R04, R05, R06, R18; R19 if approved | report, owner's OK |
| 2 Fast feedback | 2a | R07, R08 | |
| | 2b | R09, then its check after the merge, then R10 | ruleset, new measurements, decision on R17, owner's OK |
| 3 Structure (larger features pause) | 3a | R11, R12, R14 | |
| | 3b | R13 | report, owner's OK |
| 4 Fewer tests | 4 | R15, R16 | final report; the last PR deletes `docs/refactoring/` |

Inside a wave no two packages share a file. A slot that becomes free is filled with the next package of the same phase if its files are free.

### Shared files, by package

| File | Packages, in order |
|---|---|
| `.github/workflows/ci.yml` | R08, R09 |
| `.github/workflows/release.yml`, `docs/releasing.md`, `scripts/release.py` and its test | R09, R10 |
| `scripts/check.py` | R05, R08 |
| `CONTRIBUTING.md` | R05 |
| `backend/app/timeline/store.py`, `beta_readers/reading_store.py`, `generation/recap.py`, `backend/tests/test_chapter_delete.py` | R02, R11 |
| `backend/app/chapters/store.py` | R04, R11 |
| `frontend/src/components/ChapterView.tsx`, `chapterContext.ts` | R01, R13 |
| `frontend/src/components/ChapterEditor.tsx`, `PassageRewrite.tsx` | R12, R13 |
| `backend/app/generation/pipeline.py`, `backend/app/api/chapters.py` | R04, R14 (router only) |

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
| [R11](packages/R11-story-data.md) | One place for chapter and entry data | structure | Opus, high | R02, R06, R19 |
| [R12](packages/R12-frontend-duplicates.md) | Frontend duplicates and dead code | structure, tokens | Sonnet, medium | phase 2 |
| [R13](packages/R13-chapter-draft-hook.md) | Chapter editing state in one hook | structure, tokens | Opus, high | R01, R12 |
| [R14](packages/R14-estimators-import-rules.md) | Estimators to their features, import and complexity rules | structure | Sonnet, medium | R04, R06 |
| [R15](packages/R15-tests-a-l.md) | Fewer backend tests, files a to l | test amount | Opus, high | phase 3 |
| [R16](packages/R16-tests-m-z.md) | Fewer backend tests, files m to z | test amount | Opus, high | phase 3 |
| R17 | Affected backend tests per PR; the owner decides after the measurements of phase 2 | test amount | Sonnet, medium | decision |
| [R18](packages/R18-backup-prune-check.md) | Reproduce the loss of a safety backup (no PR) | bug | Sonnet, medium | R00 |
| R19 | Fix for R18, only if confirmed; own approval | bug | open | R18, before R11 |

Haiku is not used: the search for broken links, stale names and commented-out code found nothing to fix.

## 9. Status

Between updates the state is on GitHub: `gh pr list --state all --search "[R in:title"`. Updated here once per phase, in one PR.

| Phase | State |
|---|---|
| 0 | plan approved 2026-12-23, R00 open |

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

- Complexity limit 15 in ruff (R14); today one function is above it.
- Import rules and package cycle as one test (R14).
- Schema against `story_data.py` as one test (R11).
- The 15 KB limit stays.
- Time budget: CI prints the 15 slowest tests today. Guide value 2 s per backend test; no failing check, because runner speed varies.

## 12. Changes to rules and docs

- `CLAUDE.md`: README features rule becomes shorter; new rule for reading docs and i18n by section (R10).
- `backend/CLAUDE.md`: per-chapter data goes into `story_data.py` (R11).
- `frontend/CLAUDE.md`: outdated sentence that `ChaptersTab` owns `busy` state (R13).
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

**Bugs:** 1 to 4 as R01 to R04, 5 as R05.

**Data clean-up for bug 2:** decided: no clean-up and no migration.

**To be reproduced in phase 1 (R18):** `backup/auto.py:79`, a backup made before a restore may be removed by a later automatic backup.

**Filed as issues with this plan:**
- `ProjectPage.tsx`: settings of one project could be saved to another after going back in the browser history (#383). Related to the chapter key in R01, but not fixed by it. Not to be worked on while R01 is open, because both change `ProjectPage.tsx`.
- `BetaChapterPanel.tsx:25`, `DashboardOverview.tsx:27`: a failed load looks empty.
- `book/review.py:333`: an unexpected error is not logged.

**Visible differences that need a decision, not part of this series:** two ways of counting words (`chapters/store.py:32` against `export/preflight.py:72`), and different rules for when a character counts as named.

**Breaks:** none for data, API, commands or settings. Two process changes, approved: the README on `main` shows the features of the last release (R10), and a release appears a few minutes after the merge, once CI is green (R09).

**Open risks:**
- The gain on Linux may be smaller than on Windows. R07 measures it before the PR is opened as ready.
- `workflow_run` cannot be tried before R09 is merged; the dry run, the manual release and the described way back cover the gap.
- After the ruleset change `main` can turn red. Users are not affected, since they get releases only.
- A PR merged between building and merging a release PR ships with that release but appears in the next changelog.
