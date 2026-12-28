---
name: follow-ups
description: How a BookForge PR turns open work into GitHub issues instead of Risks bullets - owner checks (TD-nnn, label owner-check) for tests or decisions only the owner can do, and issues (bug, tech-debt) for known problems to fix later. Use when writing a PR's Risks or Follow-ups section, when a change leaves something unverified or a known limitation, or when working on an existing TD or issue.
---

# Follow-ups: owner checks and issues

## 1. Triage every Risks bullet
| Bullet says | Becomes |
|---|---|
| Pure information: additive migration, no frontend change, no API change | stays in **Risks** |
| A Claude-backed UI flow works (buttons, states, saved results) | a spec in the offline suite `frontend/e2e/` (fake Claude), in the same PR |
| Real Claude output is good enough (names found, length, language, a fix that locates its passage) | a spec in the live suite `frontend/e2e-live/` (structural assertions); the PR names it under **Follow-ups** as "owner may run `npm run e2e:live -- <spec>`" |
| Only the owner can confirm it: real manuscript, macOS or another machine, a full `start.cmd` run, look and feel, a product decision | **owner check** `TD-<nnn>`, label `owner-check` |
| Known wrong behaviour | **issue**, label `bug` |
| Known limitation or debt to fix later (never pruned, in-memory state, heuristic thresholds, missing test) | **issue**, label `tech-debt` |

A bug that this PR itself causes is fixed in the PR, never filed. Check older ones against `origin/main` before you call them older.

Something Claude can test itself before the PR (a script, a unit test, a local run, an offline e2e spec) is tested, not filed. Claude never runs the live suite itself: it costs real money and only the owner starts it. An owner check is still right when a live spec cannot judge the result (prose quality on a real manuscript).

## 2. Create (right after the PR is opened, so its number is known)
Write the body (fields below, without the "Created by" line) to a file in the scratchpad, then one call per follow-up:

    python scripts/followup.py --pr 88 --kind owner-check --title "Import a real book with live Claude calls" --body-file <file> --search "import real book"
    python scripts/followup.py --pr 95 --kind tech-debt --origin older --title "Activity log is never pruned" --body-file <file> --search "activity prune"

A bug or tech-debt needs `--origin older`; with `--origin this-pr` the script stops, unless the owner agreed in chat to leave it open (`--agreed`). `--class <name>` adds the label of a recurring mistake (`.claude/skills/new-feature/failure-modes.md`), so the open ones can be fixed together. `--fix-now` is only for a loss of text, data or money in normal use.

The script searches for duplicates (exit 3 lists them: comment on the existing issue instead, or re-run with `--force`), gives an owner check the next `TD-nnn`, adds "**Created by:** PR #N", creates the issue, re-checks the TD number against parallel sessions and adds the line (`TD-007 (#120): <title>` or `#121: <title>`) to the PR's `## Follow-ups` section, replacing "None".

Owner check body (fields of `.github/ISSUE_TEMPLATE/owner-check.yml`):

    ### Why it is needed
    ### Steps
    ### Possible outcomes
    ### Expected outcome
    ### Done when

Issue body (`.github/ISSUE_TEMPLATE/issue.yml`):

    ### Problem
    ### Impact
    ### What to do
    ### Done when

## 3. Writing them well
- **Steps:** exact and copy-paste ready: which start script, which project or test file, which tab and button, which command. The owner must not need to read the PR.
- **Possible outcomes:** each plausible result with its meaning and the next action, e.g. "Chapters split at every lone number: heading heuristic too loose, comment here, Claude opens a bug".
- **Expected outcome / Done when:** observable and checkable, never "works fine".
- **Issue "Done when":** a test or a behaviour that proves the fix.

## 4. Closing
- Owner check: only the owner closes it, after the check or on purpose without testing. Claude may run what it can and post the evidence as a comment, then ask; it never closes a TD. A PR that makes a TD possible or easier says `Refs #N`, never `Fixes #N` (that would auto-close it).
- Issue: the fixing PR says `Fixes #N`; it closes when the owner merges. If a later check shows it is not fixed, reopen it.
- Fix issues in batches: one PR per area for its open `bug`/`tech-debt` issues, up to the normal size limit (`CLAUDE.md`), not one PR per issue. Take all open issues of the same `class:*` label with it. At once only what has the label `fix-now` (loses text or data or costs the author money in normal use) or blocks a workflow; the rest waits for one round per milestone.
- A failed owner check becomes a `bug` issue that references the TD; the TD stays open until the owner closes it.

## 5. Multi-PR series
Each slice files its own follow-ups for what it alone leaves open. Something that a later slice of the same table will do is not a follow-up; name it in Dependencies instead.
