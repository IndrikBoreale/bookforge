# M19: Autopilot per chapter

- Status: done
- Spec: [autopilot](../features/autopilot.md)

Autopilot per chapter: draft, checks, combined Claude review, targeted passage rewrites until quality gates, rounds or cost limit stop it; approval stays manual.

## Decisions

- Autopilot per chapter only (approval stays mandatory), runs in a background thread with a JSON log per chapter, Sonnet as reviewer and Haiku for verifying rewritten passages by default, Opus writes; new version kind `autopilot` so learning (M7) ignores its notes; scene plan required.
