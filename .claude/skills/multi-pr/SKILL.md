---
name: multi-pr
description: How BookForge work that needs several pull requests is planned, sliced, branched and merged (slice table, [n/m] titles, parallel slices, subagents and models, independent review, draft PRs, migrations). Use when a task needs more than one PR, when planning a milestone, when working on one slice of a planned series, or when a PR, also a single one, needs an independent review.
---

# Work that needs several pull requests

## 1. Plan first
- Before any code: list each slice (content, dependencies) and the merge order in chat and wait for the owner's approval. It covers the whole table: every slice in it opens its own PR without asking again. A new or changed slice needs a new approval. Merging stays with the owner.
- The plan goes into `docs/features/<area>.md` as a "Slices" section (template below) plus the milestone file in `docs/roadmap/`. No code: this is slice 0, its own PR.
- Every later slice runs in a fresh session or subagent that reads only `CLAUDE.md`, the spec and the files it touches; the planning session orchestrates (section 4).

## 2. Slices
- Vertical: cut by sub-feature, not by layer. Each slice carries its own migration, service, route, frontend API, UI and i18n and works on its own once merged. Mechanical preparation (rename, move, extraction) is its own earlier slice.
- Put a size estimate into "Contains" (e.g. "~400 LoC") using the logic-line bands from `CLAUDE.md`; join a slice under ~150 LoC with its neighbour, cut one over ~900 further or say why not.
- Template:

      ## Slices
      A slice starts from `main` once everything in "Depends on" is merged.

      | # | Slice | Contains | Depends on | Branch |
      |---|---|---|---|---|
      | 0 | Spec | this file, roadmap file | – | claude/<area>-0-spec |
      | 1 | <sub-feature A> | migration, service, route, UI (~400 LoC) | 0 | claude/<area>-1-<name> |

- No PR or status column; status comes from `gh pr list --state all --search "head:claude/<area>-"`. The last slice's PR deletes the Slices section.
- The milestone's roadmap file changes only when it starts (`planned`), with slice 1 (`in progress`) and in the last slice's PR (`done`). Never "in review".

## 3. Branches, titles, labels
- Slices that share no files run in parallel from the current `main`, at most three open PRs of a series. A dependent slice starts after its predecessor is merged.
- Stacked, only when the owner asks: branch a dependent slice N+1 from slice N's branch, with base = that branch. After slice N is merged: rebase onto `main`, set the base to `main`, run `scripts/check`.
- Every PR of a series is opened as a **draft** and marked "Ready for review" only when its review (section 5, if required) and corrections are done and CI is green.
- Title `[n/m] <what changes>`; description "Next: [n+1/m] <slice>", preceded by "Depends on PR #N, merge after it." if it does.
- Release label by what the slice alone changes for the user (`docs/releasing.md`): mechanical and preparatory slices `release:none`, the slice that makes the feature usable `release:minor`.
- Migrations: timestamped files never clash across open slices; details in the `backend-patterns` skill (never run an unmerged migration on real `data/`).

## 4. Orchestrator loop
For each slice after slice 0 (done in the planning session itself):
1. Start its worker in its own worktree, with the brief below:
   - a large topic the owner wants to steer: a fresh session (`start_session`, context "fresh", initiation "user_asked");
   - a small, clearly bounded package: a subagent. Name its model at every start: Sonnet by default; Opus for the areas `CLAUDE.md` names for review and for unclear dependencies; Haiku only for mechanical searches.

       Slice [n/m] of <area>: <row "Contains" from the Slices table in docs/features/<area>.md>.
       Branch claude/<area>-<n>-<name> from the latest origin/main. Follow CLAUDE.md and the multi-pr skill.
       When scripts/check is green, open the draft PR (approved with the slice table) titled "[n/m] <what changes>"
       with its release:* label (docs/releasing.md) and the description from section 3.
       File its owner checks and issues (follow-ups skill). Never merge. Then stop.

   A subagent's brief also names the files it may change and the acceptance commands, and says: stop and report if another file is needed, after two failed attempts or on an unexpected test failure; what matters for security goes only into the report.
2. When it reports, confirm the PR exists (`gh pr list --state open --search "head:claude/<area>-<n>-"`); if not, answer the worker or ask the owner, never open it yourself. Then have it reviewed if required (section 5) and, once CI is green, mark it ready (`gh pr ready <pr>`).
3. Wait for the merge in the background (Bash `run_in_background`): `scripts/wait-merge.sh <pr>` (Windows `scripts/wait-merge.ps1`); exit 0 merged, 1 closed. CI, conflicts and review comments stay with Auto-fix in the slice session; for a subagent's PR, start a new subagent on its branch.
4. Exit 0: report the merge in one line, start the slices that are now free. Exit 1: stop and ask the owner. After the last slice: report the series done.
- If the app refuses to start a session after an automatic event, it shows a "New task" card; tell the owner one click starts it. Never do the slice in the orchestrator.

## 5. Independent review
For every PR, single or slice, in an area for which `CLAUDE.md` requires it. Other PRs need none, so that small PRs stay cheap.
- The PR is opened as a draft and stays one during the review. The session that opened it starts the review; in a series the orchestrator does.
- The reviewer is a new subagent (model: section 4) that knows nothing of the implementation. It reads the diff and the code around it, runs the tests and looks for cases the tests do not cover.
- Findings are corrected on the PR's branch. What stays open goes to the owner as an issue (`follow-ups` skill); what matters for security goes only into the report.
- When the corrections are in and CI is green, the session that started the review marks the PR "Ready for review" (`gh pr ready <pr>`).
