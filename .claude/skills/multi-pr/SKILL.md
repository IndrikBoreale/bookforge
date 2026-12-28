---
name: multi-pr
description: How BookForge work that needs several pull requests is planned, sliced, branched and merged (slice table, [n/m] titles, parallel slices, subagents and models, independent review, migrations). Use when a task needs more than one PR, when planning a milestone, when working on one slice of a planned series, or when a PR, also a single one, needs an independent review.
---

# Work that needs several pull requests

## 1. Plan first
- Before any code: list each slice (content, dependencies) and the merge order in chat and wait for the owner's approval. It covers the whole table: every slice in it opens its own PR without asking again. A new or changed slice needs a new approval. Merging stays with the owner.
- The plan goes into `docs/features/<area>.md` as a "Slices" section (template below) plus the milestone file in `docs/roadmap/`. It is the first commit of slice 1. Only when several slices start in parallel at once is it slice 0, its own PR without code.
- Every slice after the one with the plan runs in a fresh session or subagent that reads only `CLAUDE.md`, the spec and the files it touches; the planning session orchestrates (section 4).

## 2. Slices
- Vertical: cut by sub-feature, not by layer. Each slice carries its own migration, service, route, frontend API, UI and i18n and works on its own once merged. Mechanical preparation (rename, move, extraction) is the first commits of the slice that needs it, its own earlier slice only when several parallel slices build on it.
- Put a size estimate into "Contains" (e.g. "~800 LoC"): aim at 600–1200 logic lines, join a slice under ~400 with its neighbour, cut one over ~1200 further or say why not. Every slice costs a new session that reads everything again, so when in doubt make fewer.
- "Main files" names the existing files a slice changes most. Slices that share one are joined, or depend on each other.
- A table approved under older sizes keeps its slices.
- Template:

      ## Slices
      A slice starts from `main` once everything in "Depends on" is merged.

      | # | Slice | Contains | Main files | Depends on | Branch |
      |---|---|---|---|---|---|
      | 1 | <sub-feature A> | this file, roadmap file, migration, service, route, UI (~800 LoC) | <files> | – | claude/<area>-1-<name> |
      | 2 | <sub-feature B> | service, route, UI (~700 LoC) | <files> | 1 | claude/<area>-2-<name> |

- No PR or status column; status comes from `gh pr list --state all --search "head:claude/<area>-"`. The last slice's PR deletes the Slices section.
- The milestone's roadmap file changes only when it starts (`planned`), with slice 1 (`in progress`) and in the last slice's PR (`done`). Never "in review".

## 3. Branches, titles, labels
- Slices that share no files run in parallel from the current `main`, at most three open PRs of a series. A dependent slice starts after its predecessor is merged.
- Stacked, only when the owner asks: branch a dependent slice N+1 from slice N's branch, with base = that branch. After slice N is merged: rebase onto `main`, set the base to `main`, run `scripts/check`.
- No drafts: run `scripts/check`, push the branch, have it reviewed if required (section 5), correct the findings, then open the PR.
- Title `[n/m] <what changes>`; description "Next: [n+1/m] <slice>", preceded by "Depends on PR #N, merge after it." if it does.
- Release label by what the slice alone changes for the user (`docs/releasing.md`): mechanical and preparatory slices `release:none`, the slice that makes the feature usable `release:minor`.
- Migrations: timestamped files never clash across open slices; details in the `backend-patterns` skill (never run an unmerged migration on real `data/`).

## 4. Orchestrator loop
For each slice (a slice 0 is done in the planning session itself):
1. Start its worker in its own worktree, with the brief below:
   - a large topic the owner wants to steer: a fresh session (`start_session`, context "fresh", initiation "user_asked");
   - a small, clearly bounded package: a subagent. Name its model at every start: Sonnet by default; Opus for the areas `CLAUDE.md` names for review and for unclear dependencies; Haiku only for mechanical searches.

       Slice [n/m] of <area>: <row "Contains" from the Slices table in docs/features/<area>.md>.
       Branch claude/<area>-<n>-<name> from the latest origin/main. Follow CLAUDE.md and the multi-pr skill.
       When scripts/check is green and the independent review, if CLAUDE.md requires one, is done and corrected,
       open the PR (approved with the slice table) titled "[n/m] <what changes>"
       with its release:* label (docs/releasing.md) and the description from section 3.
       File its owner checks and issues (follow-ups skill). Never merge. Then stop.

   A subagent cannot start its own review: if one is required, its brief says to push the branch, report and stop without a PR.
   A subagent's brief also names the files it may change and the acceptance commands, and says: stop and report if another file is needed, after two failed attempts or on an unexpected test failure; what matters for security goes only into the report.
2. If a subagent stopped for its review, start the review (section 5) and send the findings back to it; it corrects them and opens the PR. When the worker is done, confirm the PR exists (`gh pr list --state open --search "head:claude/<area>-<n>-"`); if not, answer the worker or ask the owner, never open it yourself.
3. Wait for the merge in the background (Bash `run_in_background`): `scripts/wait-merge.sh <pr>` (Windows `scripts/wait-merge.ps1`); exit 0 merged, 1 closed. CI, conflicts and review comments stay with Auto-fix in the slice session; for a subagent's PR, start a new subagent on its branch.
4. Exit 0: report the merge in one line, start the slices that are now free. Exit 1: stop and ask the owner. After the last slice: report the series done.
- If the app refuses to start a session after an automatic event, it shows a "New task" card; tell the owner one click starts it. Never do the slice in the orchestrator.

## 5. Independent review
For every PR, single or slice, in an area for which `CLAUDE.md` requires it. Other PRs need none, so that small PRs stay cheap.
- It runs on the pushed branch (`git diff origin/main...<branch>`) before the PR is opened. The session that wrote the change starts it; for a subagent's slice the orchestrator does.
- The reviewer is a new subagent (model: section 4) that knows nothing of the implementation. It reads the diff and the code around it, runs the affected test files (CI runs the complete suites) and looks for cases the tests do not cover, with the questions in `.claude/skills/new-feature/failure-modes.md`. For each finding it says if this change caused it or if it is older, checked against `origin/main`.
- Findings caused by this change are corrected on the branch, never in a later PR. An older bug becomes an issue (`follow-ups` skill), unless it loses the author's data in the very workflow this change touches or is the same mistake a bug-fix PR fixes. What matters for security goes only into the report.
- At most two rounds; the second looks only at the corrections. If a serious finding is still open after it, the owner decides.
- Then `scripts/check` runs once more and the PR is opened; without a slice table only with the owner's approval. Its "How was it tested?" names the review, and it gets the label `reviewed` (`gh pr create --label release:<type> --label reviewed`). Never set the label without a finished review; only the owner may waive one. A later push with new logic needs a new look before the merge: remove the label until then.
