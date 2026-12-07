---
name: multi-pr
description: How BookForge work that needs several pull requests is planned, sliced, branched and merged (slice table, [n/m] titles, draft PRs for parallel slices, migrations across slices). Use when a task needs more than one PR, when planning a milestone, or when working on one slice of a planned series.
---

# Work that needs several pull requests

## 1. Announce and plan first
- Before any code: list each slice (content, dependencies) and the required merge order in chat, and wait for the owner's approval.
- That approval covers the whole table: every slice in it opens its own PR without asking again (exception in `CLAUDE.md`). A slice that is not in the table, or a changed table, needs a new approval. Merging stays with the owner.
- The plan goes into `docs/features/<area>.md` as a "Slices" section (template below) plus the milestone row in `docs/ROADMAP.md`. No code. This is slice 0, its own PR.
- Every later slice runs in a fresh session that reads only `CLAUDE.md`, the spec and the files it touches. The planning session stays open as the orchestrator (section 5) and starts those sessions itself.

## 2. Vertical slices
- Cut by sub-feature, not by layer: each slice carries its own migration, service, route, frontend API file, UI and i18n, and works on its own once merged.
- Mechanical preparation (rename, move, extraction) that later slices need is its own slice before them.
- Size each slice with the logic-line bands from `CLAUDE.md`: put an estimate into "Contains" (e.g. "~400 LoC"), so approving the table also approves the sizes. Join a slice under ~150 LoC with its neighbour; cut a slice over ~900 LoC further, or note why it cannot be split.

## 3. Slices section template

    ## Slices
    Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

    | # | Slice | Contains | Depends on | Branch |
    |---|---|---|---|---|
    | 0 | Spec | this file, ROADMAP row | – | claude/<area>-0-spec |
    | 1 | <sub-feature A> | migration, service, route, UI (~400 LoC) | 0 | claude/<area>-1-<name> |
    | 2 | <sub-feature B> | service, route, UI (~300 LoC) | 1 | claude/<area>-2-<name> |

- The table has no PR or status column, so a slice never needs an extra "record PR #N" commit. Status comes from GitHub: `gh pr list --state all --search "head:claude/<area>-"`.
- The last slice's PR deletes the Slices section from the spec: it is planning history, and GitHub keeps the PRs.
- `docs/ROADMAP.md` changes only when the milestone starts (`planned`), after the first merged slice (`in progress`, rides along with slice 1) and in the last slice's PR (`done`), not per slice. Never write "in review": the owner's merge is the acceptance.

## 4. Branches and merge order
- Start slice N+1 only after slice N is merged, branching from the current `main`. Nothing can then be merged in the wrong order.
- Exception, only when the owner asks for slices in parallel: branch slice N+1 from slice N's branch and open its PR as a **draft** with base = slice N's branch. A draft cannot be merged, so the order is enforced. After slice N is merged: rebase onto `main`, set the base to `main`, run `scripts/check`, then mark it ready for review.
- Title `[n/m] <what changes>`; description: "Depends on PR #N, merge after it. Next: [n+1/m] <slice>".
- A merged slice is on `main` but not yet with users: they get only releases (branch `stable`, `docs/releasing.md`). So a series may sit half-merged on `main`; the owner merges the release PR after the last slice.
- Release label per slice by what that slice alone changes for the user (`docs/releasing.md`): mechanical and preparatory slices `release:none`, the slice that makes the feature usable `release:minor`.

## 5. Orchestrator loop
The planning session drives the series, so the owner only merges. For each slice, starting with slice 0:
1. **Start the slice.** Slice 0 is done in the planning session itself. For every later slice, start a fresh session in its own worktree (`start_session`, context "fresh", initiation "user_asked": the table approval asked for it) with this brief:

       Slice [n/m] of <area>: <row "Contains" from the Slices table in docs/features/<area>.md>.
       Branch claude/<area>-<n>-<name> from the latest origin/main. Follow CLAUDE.md and the multi-pr skill.
       When scripts/check is green, open the PR (approved with the slice table) titled "[n/m] <what changes>"
       with its release:* label (docs/releasing.md), description "Depends on PR #<prev>, merge after it. Next: [n+1/m] <slice>".
       File its owner checks and issues (follow-ups skill). Do not merge. Then stop.

2. **Check the PR.** When the slice session reports, confirm its PR exists: `gh pr list --state open --search "head:claude/<area>-<n>-"`. If not, answer the session or ask the owner; do not open it yourself.
3. **Wait for the merge** with a background command (Bash, `run_in_background`), not a loop of tool calls: `scripts/wait-merge.sh <pr>` (Windows: `scripts/wait-merge.ps1 <pr>`). It exits 0 on merged and 1 on closed. CI, conflicts and review comments stay with Auto-fix in the slice session.
4. **Next slice.** Exit 0: report the merge in one line and go to step 1 for the next slice. Exit 1 (closed without merge): stop and ask the owner. After the last slice: report that the series is done and the release PR can now be merged.
- If the app refuses to start a session after an automatic event, it shows the slice as a "New task" card instead; tell the owner one click starts it. Never do the slice in the orchestrator instead.
- Parallel slices (section 4 exception) skip step 3 between them; the orchestrator waits only for the slice it needs before rebasing the next.

## 6. Migrations (`backend/app/migrations/<db>_db/`)
- Naming rules: `backend/CLAUDE.md` (Storage). New files are `YYYYMMDDHHMM_<name>.py` and are tracked by name in `schema_migrations`, so any number of open slices may add migrations to the same database.
- A step runs once per database even if a file with a newer timestamp was merged first, so slices may merge in any order as far as migrations are concerned.
- Do not run an unmerged migration against your real `data/` projects: it stays recorded as applied, and if the file changes before merging, the database never sees the final version. Use test data.
