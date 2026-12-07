---
name: multi-pr
description: How BookForge work that needs several pull requests is planned, sliced, branched and merged (slice table, [n/m] titles, draft PRs for parallel slices, migrations across slices). Use when a task needs more than one PR, when planning a milestone, or when working on one slice of a planned series.
---

# Work that needs several pull requests

## 1. Plan first
- Before any code: list each slice (content, dependencies) and the merge order in chat and wait for the owner's approval. It covers the whole table: every slice in it opens its own PR without asking again. A new or changed slice needs a new approval. Merging stays with the owner.
- The plan goes into `docs/features/<area>.md` as a "Slices" section (template below) plus the milestone file in `docs/roadmap/`. No code: this is slice 0, its own PR.
- Every later slice runs in a fresh session that reads only `CLAUDE.md`, the spec and the files it touches; the planning session orchestrates (section 4).

## 2. Slices
- Vertical: cut by sub-feature, not by layer. Each slice carries its own migration, service, route, frontend API, UI and i18n and works on its own once merged. Mechanical preparation (rename, move, extraction) is its own earlier slice.
- Put a size estimate into "Contains" (e.g. "~400 LoC") using the logic-line bands from `CLAUDE.md`; join a slice under ~150 LoC with its neighbour, cut one over ~900 further or say why not.
- Template:

      ## Slices
      Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

      | # | Slice | Contains | Depends on | Branch |
      |---|---|---|---|---|
      | 0 | Spec | this file, roadmap file | – | claude/<area>-0-spec |
      | 1 | <sub-feature A> | migration, service, route, UI (~400 LoC) | 0 | claude/<area>-1-<name> |

- No PR or status column; status comes from `gh pr list --state all --search "head:claude/<area>-"`. The last slice's PR deletes the Slices section.
- The milestone's roadmap file changes only when it starts (`planned`), with slice 1 (`in progress`) and in the last slice's PR (`done`). Never "in review".

## 3. Branches, titles, labels
- Start slice N+1 from the current `main` only after slice N is merged.
- Parallel slices, only when the owner asks: branch N+1 from slice N's branch and open it as a **draft** with base = slice N's branch. After slice N is merged: rebase onto `main`, set the base to `main`, run `scripts/check`, mark it ready.
- Title `[n/m] <what changes>`; description "Depends on PR #N, merge after it. Next: [n+1/m] <slice>".
- Release label by what the slice alone changes for the user (`docs/releasing.md`): mechanical and preparatory slices `release:none`, the slice that makes the feature usable `release:minor`.
- Migrations: timestamped files never clash across open slices; details in the `backend-patterns` skill (never run an unmerged migration on real `data/`).

## 4. Orchestrator loop
For each slice after slice 0 (done in the planning session itself):
1. Start a fresh session in its own worktree (`start_session`, context "fresh", initiation "user_asked") with this brief:

       Slice [n/m] of <area>: <row "Contains" from the Slices table in docs/features/<area>.md>.
       Branch claude/<area>-<n>-<name> from the latest origin/main. Follow CLAUDE.md and the multi-pr skill.
       When scripts/check is green, open the PR (approved with the slice table) titled "[n/m] <what changes>"
       with its release:* label (docs/releasing.md), description "Depends on PR #<prev>, merge after it. Next: [n+1/m] <slice>".
       File its owner checks and issues (follow-ups skill). Do not merge. Then stop.

2. When it reports, confirm the PR exists (`gh pr list --state open --search "head:claude/<area>-<n>-"`); if not, answer the session or ask the owner, never open it yourself.
3. Wait for the merge in the background (Bash `run_in_background`): `scripts/wait-merge.sh <pr>` (Windows `scripts/wait-merge.ps1`); exit 0 merged, 1 closed. CI, conflicts and review comments stay with Auto-fix in the slice session.
4. Exit 0: report the merge in one line, start the next slice. Exit 1: stop and ask the owner. After the last slice: report the series done.
- If the app refuses to start a session after an automatic event, it shows a "New task" card; tell the owner one click starts it. Never do the slice in the orchestrator. Parallel slices skip step 3 between them.
