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

Something Claude can test itself before the PR (a script, a unit test, a local run, an offline e2e spec) is tested, not filed. Claude never runs the live suite itself: it costs real money and only the owner starts it. An owner check is still right when a live spec cannot judge the result (prose quality on a real manuscript).

## 2. Before creating
- Search for duplicates: `gh issue list --state all --search "<2-3 keywords>"`. If one exists, comment on it with the new PR instead of creating another.
- Next TD number: `gh issue list --label owner-check --state all --limit 500 --json title --jq '[.[].title | capture("^TD-(?<n>[0-9]+)").n | tonumber] | max // 0'`, plus 1, three digits (`TD-007`).

## 3. Create (right after the PR is opened, so its number is known)
Write the body to a file in the scratchpad, then:

    gh issue create --title "TD-007: Import a real book with live Claude calls" --label owner-check --body-file <file>
    gh issue create --title "Activity log is never pruned" --label tech-debt --body-file <file>

Owner check body (same fields as `.github/ISSUE_TEMPLATE/owner-check.yml`):

    **Created by:** PR #88
    ### Why it is needed
    ### Steps
    ### Possible outcomes
    ### Expected outcome
    ### Done when

Issue body (`.github/ISSUE_TEMPLATE/issue.yml`):

    **Created by:** PR #95
    ### Problem
    ### Impact
    ### What to do
    ### Done when

Then re-run the number query: if another session took the same `TD-nnn`, rename yours (`gh issue edit <n> --title ...`). Finally list them in the PR: `gh pr edit <pr> --body-file <file>` with `## Follow-ups` lines like `TD-007 (#120): <title>` and `#121: <title>`, or `None`.

## 4. Writing them well
- **Steps:** exact and copy-paste ready: which start script, which project or test file, which tab and button, which command. The owner must not need to read the PR.
- **Possible outcomes:** each plausible result with its meaning and the next action, e.g. "Chapters split at every lone number: heading heuristic too loose, comment here, Claude opens a bug".
- **Expected outcome / Done when:** observable and checkable, never "works fine".
- **Issue "Done when":** a test or a behaviour that proves the fix.

## 5. Closing
- Owner check: only the owner closes it, after the check or on purpose without testing. Claude may run what it can and post the evidence as a comment, then ask; it never closes a TD. A PR that makes a TD possible or easier says `Refs #N`, never `Fixes #N` (that would auto-close it).
- Issue: the fixing PR says `Fixes #N`; it closes when the owner merges. If a later check shows it is not fixed, reopen it.
- A failed owner check becomes a `bug` issue that references the TD; the TD stays open until the owner closes it.

## 6. Multi-PR series
Each slice files its own follow-ups for what it alone leaves open. Something that a later slice of the same table will do is not a follow-up; name it in Dependencies instead.
